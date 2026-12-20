"""Flag unusual invoice amounts with two robust outlier rules.

Pure Python (standard library only, no Django) so it can be unit-tested on
plain lists and explained line by line. See docs/anomaly-detection.md.

The idea
--------
For one group of amounts (one client, one invoice type) we ask two
independent questions, each robust to the outliers we are trying to find:

1. Robust z-score (Iglewicz & Hoaglin, 1993)
       z = 0.6745 * (x - median) / MAD
   MAD = median(|x_i - median|). For normally distributed data
   MAD ~= 0.6745 * sigma, so the 0.6745 factor puts z on the familiar
   "standard deviations" scale. Flag when |z| > 3.5.
   Unlike mean/std, a single huge invoice cannot drag the median or MAD
   towards itself and hide.

2. IQR rule (Tukey's fences)
       IQR = Q3 - Q1
       distance = how far x lies outside [Q1, Q3], measured in IQRs
   Flag when distance > 1.5 (i.e. below Q1 - 1.5*IQR or above Q3 + 1.5*IQR).

Combining them
--------------
The two methods use different units and thresholds, so each is first
divided by its own threshold ("ratio" = 1.0 means exactly at its threshold):

       r_z   = |z| / 3.5
       r_iqr = distance / 1.5
       score = (r_z + r_iqr) / 2        flag if score >= 1

Averaging means one method can carry a strong case on its own, while a
borderline result from one method is not enough without the other.

Edge cases
----------
* Fewer than MIN_SAMPLES amounts: quartiles and medians of a handful of
  numbers are not meaningful, so the group is reported as
  "insufficient_data" and nothing is flagged.
* MAD = 0 (more than half the amounts are identical, e.g. a fixed monthly
  fee): fall back to the mean absolute deviation around the median,
  scaled by sqrt(pi/2) ~= 1.2533 (for normal data MeanAD = sigma*sqrt(2/pi)).
  If that is 0 too, every amount is identical and nothing is unusual.
* IQR = 0: the box has no width, so "how many IQRs away" is undefined.
  The IQR rule abstains and the score is the robust z ratio alone.
* Tightly clustered amounts (e.g. a 600.00 fee with small variations): the
  MAD can be tiny, which would make a 10 EUR difference look like many
  standard deviations. The spread used by the robust z-score is therefore at
  least MIN_RELATIVE_SPREAD (5%) of the median: a "practical significance"
  floor, so only differences that matter in money terms are flagged.

What "score >= 1" means for normal data
---------------------------------------
For a normal distribution, Q1/Q3 sit at -/+0.6745 sigma and IQR = 1.349 sigma.
A point t sigmas above the median then has r_z = t/3.5 and
r_iqr = (t - 0.6745) / (1.349 * 1.5). Solving (r_z + r_iqr) / 2 = 1 gives
t ~= 2.99: the combined rule flags roughly "beyond 3 sigma", which is about
0.27% of perfectly normal invoices (tested in tests/test_anomaly.py).
"""
import math
import statistics
from dataclasses import dataclass, field

MIN_SAMPLES = 8
Z_THRESHOLD = 3.5
IQR_K = 1.5
MIN_RELATIVE_SPREAD = 0.05         # spread is at least 5% of the median
MAD_TO_SIGMA = 0.6745              # Phi^-1(0.75): MAD ~= 0.6745 * sigma
MEANAD_TO_SIGMA = math.sqrt(math.pi / 2)  # ~1.2533: sigma ~= 1.2533 * MeanAD


@dataclass
class PointScore:
    index: int                 # position in the input list
    value: float
    robust_z: float
    iqr_distance: float | None  # None when the IQR rule abstained (IQR = 0)
    score: float
    direction: str              # "high" or "low"
    flagged: bool
    flagged_by: list = field(default_factory=list)


@dataclass
class GroupResult:
    status: str                 # "ok" or "insufficient_data"
    n: int
    median: float | None = None
    mad: float | None = None
    sigma: float | None = None        # spread used for the robust z-score
    scale_method: str | None = None   # "mad", "meanad", "floor" or "constant"
    q1: float | None = None
    q3: float | None = None
    iqr: float | None = None
    points: list = field(default_factory=list)

    @property
    def flagged(self):
        return [p for p in self.points if p.flagged]


def median_absolute_deviation(values, center):
    return statistics.median(abs(v - center) for v in values)


def robust_z_scores(values, min_sigma=0.0):
    """Return (z_scores, median, mad, sigma, scale_method).

    sigma is a robust estimate of the standard deviation:
      MAD / 0.6745                 normally,
      1.2533 * MeanAD              if MAD = 0,
    never smaller than min_sigma. z = (x - median) / sigma, which equals the
    textbook 0.6745 * (x - median) / MAD when the MAD branch is used.
    """
    med = statistics.median(values)
    mad = median_absolute_deviation(values, med)
    if mad > 0:
        sigma, method = mad / MAD_TO_SIGMA, 'mad'
    else:
        # MAD = 0: more than half the values equal the median.
        sigma, method = MEANAD_TO_SIGMA * statistics.fmean(abs(v - med) for v in values), 'meanad'

    if sigma < min_sigma:
        sigma, method = min_sigma, 'floor'
    if sigma == 0:
        # All values identical (and median 0, so no floor): nothing deviates.
        return [0.0 for _ in values], med, mad, 0.0, 'constant'
    return [(v - med) / sigma for v in values], med, mad, sigma, method


def quartiles(values):
    """Q1 and Q3 with linear interpolation (same as numpy's default and
    Excel's QUARTILE.INC)."""
    q1, _, q3 = statistics.quantiles(values, n=4, method='inclusive')
    return q1, q3


def iqr_distances(values):
    """Distance outside [Q1, Q3] in units of IQR (0 inside the box).

    Returns (distances_or_None, q1, q3, iqr); distances is None when IQR = 0.
    """
    q1, q3 = quartiles(values)
    iqr = q3 - q1
    if iqr == 0:
        return None, q1, q3, iqr
    distances = []
    for v in values:
        if v > q3:
            distances.append((v - q3) / iqr)
        elif v < q1:
            distances.append((q1 - v) / iqr)
        else:
            distances.append(0.0)
    return distances, q1, q3, iqr


def score_amounts(values, *, min_samples=MIN_SAMPLES, z_threshold=Z_THRESHOLD, iqr_k=IQR_K,
                  min_relative_spread=MIN_RELATIVE_SPREAD):
    """Score every amount in one group. Returns a GroupResult."""
    values = [float(v) for v in values]
    n = len(values)
    if n < min_samples:
        return GroupResult(status='insufficient_data', n=n)

    floor = min_relative_spread * abs(statistics.median(values))
    zs, med, mad, sigma, scale_method = robust_z_scores(values, min_sigma=floor)
    distances, q1, q3, iqr = iqr_distances(values)

    points = []
    for i, (value, z) in enumerate(zip(values, zs)):
        r_z = abs(z) / z_threshold
        flagged_by = ['robust_z'] if abs(z) > z_threshold else []

        if distances is None:
            dist = None
            score = r_z                       # IQR rule abstains
        else:
            dist = distances[i]
            r_iqr = dist / iqr_k
            score = (r_z + r_iqr) / 2
            if dist > iqr_k:
                flagged_by.append('iqr')

        points.append(PointScore(
            index=i, value=value, robust_z=z, iqr_distance=dist,
            score=score, direction='high' if value >= med else 'low',
            flagged=score >= 1.0, flagged_by=flagged_by,
        ))

    return GroupResult(
        status='ok', n=n, median=med, mad=mad, sigma=sigma, scale_method=scale_method,
        q1=q1, q3=q3, iqr=iqr, points=points,
    )
