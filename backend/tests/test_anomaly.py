"""Unit tests for core/anomaly.py: plain lists in, numbers out, no database.

Expected values are worked out by hand in the comments so they can be
checked without running anything.
"""
import math
import random
import statistics

import pytest

from core.anomaly import (
    MIN_SAMPLES, quartiles, robust_z_scores, score_amounts, iqr_distances,
)


# --- the building blocks -------------------------------------------------------

def test_robust_z_by_hand():
    # median = 3; |x - 3| = [2, 1, 0, 1, 97] -> MAD = median = 1
    # z(100) = 0.6745 * 97 / 1 = 65.4265 ; z(1) = 0.6745 * -2 = -1.349
    zs, med, mad, sigma, method = robust_z_scores([1, 2, 3, 4, 100])

    assert (med, mad, method) == (3, 1, 'mad')
    assert sigma == pytest.approx(1 / 0.6745)
    assert zs[4] == pytest.approx(65.4265)
    assert zs[0] == pytest.approx(-1.349)


def test_quartiles_use_linear_interpolation():
    # n = 8, positions are 0-based: Q1 at 0.25*(n-1) = 1.75 -> 2 + 0.75*(3-2) = 2.75
    #                                Q3 at 0.75*(n-1) = 5.25 -> 6 + 0.25*(7-6) = 6.25
    assert quartiles([1, 2, 3, 4, 5, 6, 7, 8]) == (2.75, 6.25)


def test_iqr_distance_is_measured_in_iqrs_outside_the_box():
    values = [1, 2, 3, 4, 5, 6, 7, 8, 20]
    distances, q1, q3, iqr = iqr_distances(values)

    # Q1 = 3, Q3 = 7, IQR = 4. 20 lies (20 - 7) / 4 = 3.25 IQRs above Q3.
    assert (q1, q3, iqr) == (3, 7, 4)
    assert distances[-1] == pytest.approx(3.25)
    assert distances[4] == 0.0          # 5 is inside the box


# --- end-to-end scoring ------------------------------------------------------------

def test_single_high_outlier_is_flagged_by_both_methods():
    amounts = [600, 610, 590, 620, 580, 605, 595, 615, 7800]

    result = score_amounts(amounts)

    assert result.status == 'ok'
    assert [p.value for p in result.flagged] == [7800]
    outlier = result.flagged[0]
    assert outlier.direction == 'high'
    assert outlier.flagged_by == ['robust_z', 'iqr']


def test_low_outlier_is_flagged_with_direction_low():
    amounts = [600, 610, 590, 620, 580, 605, 595, 615, 3]

    flagged = score_amounts(amounts).flagged

    assert [(p.value, p.direction) for p in flagged] == [(3, 'low')]


def test_combined_score_is_the_mean_of_threshold_ratios():
    result = score_amounts([1, 2, 3, 4, 5, 6, 7, 8, 20])
    p = result.points[-1]

    assert p.score == pytest.approx((abs(p.robust_z) / 3.5 + p.iqr_distance / 1.5) / 2)


def test_false_positive_rate_on_normal_data_is_about_three_sigma():
    # For normal data the combined rule works out to "beyond ~2.99 sigma"
    # (derivation in core/anomaly.py), i.e. ~0.27% of points. With 20,000
    # points that is ~55 expected flags; allow sampling noise either side.
    rng = random.Random(1)
    amounts = [rng.gauss(1000, 100) for _ in range(20_000)]

    rate = len(score_amounts(amounts).flagged) / len(amounts)

    assert 0.0015 < rate < 0.0045
    # Everything flagged really is far out (> 2.8 sigma from 1000).
    assert all(abs(p.value - 1000) > 280 for p in score_amounts(amounts).flagged)


def test_result_does_not_depend_on_input_order():
    amounts = [600, 610, 590, 620, 580, 605, 595, 615, 7800, 5]
    shuffled = amounts[:]
    random.Random(3).shuffle(shuffled)

    assert sorted(p.value for p in score_amounts(amounts).flagged) == \
        sorted(p.value for p in score_amounts(shuffled).flagged)


def test_robust_methods_resist_masking_where_classical_z_fails():
    # Two equal outliers inflate the mean and standard deviation so much that
    # the classical z-score of each is only ~1.9: both would be missed.
    amounts = [100, 102, 98, 101, 99, 103, 97, 100, 1000, 1000]
    mean, sd = statistics.fmean(amounts), statistics.stdev(amounts)
    assert (1000 - mean) / sd < 3

    flagged = score_amounts(amounts).flagged

    assert sorted(p.value for p in flagged) == [1000, 1000]


# --- edge cases ------------------------------------------------------------------------

def test_too_few_invoices_returns_insufficient_data():
    result = score_amounts([10, 20, 30, 10_000][: MIN_SAMPLES - 1] * 1)

    assert result.status == 'insufficient_data'
    assert result.points == [] and result.flagged == []


def test_exactly_min_samples_is_enough():
    assert score_amounts(list(range(1, MIN_SAMPLES + 1))).status == 'ok'


def test_mad_zero_falls_back_to_mean_absolute_deviation():
    # 7 identical monthly fees, then 12 and 50.
    # median = 10; |x - 10| = [0]*7 + [2, 40]  -> MAD = 0 (more than half are 0)
    # MeanAD = 42 / 9 = 4.6667 ; sigma = sqrt(pi/2) * 4.6667 = 5.849
    #   (larger than the 5% floor, 0.05 * 10 = 0.5, so the floor does not apply)
    # z(50) = 40 / 5.849 = 6.839 ; z(12) = 2 / 5.849 = 0.342
    # Quartiles are both 10, IQR = 0 -> the IQR rule abstains.
    amounts = [10] * 7 + [12, 50]

    result = score_amounts(amounts)

    assert (result.mad, result.scale_method, result.iqr) == (0, 'meanad', 0)
    assert result.points[-1].robust_z == pytest.approx(40 / (math.sqrt(math.pi / 2) * 42 / 9))
    assert result.points[-1].iqr_distance is None
    assert [p.value for p in result.flagged] == [50]   # 12 is not unusual


def test_all_identical_amounts_flag_nothing():
    result = score_amounts([99.0] * 12)

    assert result.scale_method == 'floor'   # MAD = MeanAD = 0, floor = 4.95
    assert result.flagged == []
    assert all(p.score == 0 for p in result.points)


def test_tight_cluster_does_not_flag_trivial_differences():
    # median 600, MAD = 2 -> without a floor sigma = 2.97 and 590.25 would sit
    # 3.3 "sigmas" low. The 5% floor makes sigma at least 30, so a 10 EUR
    # difference on a 600 EUR fee is not flagged; the 9000 still is.
    amounts = [600, 600, 600, 600, 610.5, 590.25, 605, 598, 9000]

    result = score_amounts(amounts)

    assert result.scale_method == 'floor'
    assert result.sigma == pytest.approx(30)
    assert [p.value for p in result.flagged] == [9000]


def test_all_zero_amounts_are_constant():
    assert score_amounts([0.0] * 10).scale_method == 'constant'


def test_accepts_decimal_amounts():
    from decimal import Decimal
    amounts = [Decimal('600.00')] * 4 + [Decimal('610.50'), Decimal('590.25'),
                                         Decimal('605.00'), Decimal('598.00'), Decimal('9000.00')]

    assert [p.value for p in score_amounts(amounts).flagged] == [9000.0]
