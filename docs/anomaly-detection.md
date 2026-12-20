# Task 3: invoice anomaly detection

**Endpoint:** `GET /api/invoices/anomalies/` (optional `?client=<id>`, `?type=expense|revenue`)
**Code:** `backend/core/anomaly.py` (pure maths, standard library only), `backend/invoices/anomalies.py`
(database → groups → JSON), `frontend/src/components/AnomalyPanel.js`
**Tests:** `tests/test_anomaly.py` (16 unit tests), `tests/test_anomaly_endpoint.py` (12), `anomalyFormat.test.js` (4)

## The question
"Is this invoice's amount unusual *for this client and this kind of invoice*?"
Invoices are grouped by **(client, invoice type)**. A 5,000 EUR invoice is routine for one
business and extraordinary for another, and expenses and revenue have different scales.
The tests check that a large *revenue* invoice cannot hide a large *expense*.

## Why not mean and standard deviation?
The classical z-score `(x − mean) / sd` is distorted by exactly the values we're looking for.
One huge invoice pulls the mean up and inflates the standard deviation, so it ends up
looking less extreme. With two outliers it gets worse ("masking"). A test reproduces this:

```
amounts = 100, 102, 98, 101, 99, 103, 97, 100, 1000, 1000
classical z of 1000 ≈ 1.9   → missed by a "z > 3" rule
robust z of 1000   ≈ 179   → flagged   (σ = 5.03: here the 5 % floor applies, see Edge cases)
```

The **median** and the **median absolute deviation (MAD)** both have a 50% breakdown point.
Almost half the data can be garbage before they move arbitrarily far.

## Method 1: robust z-score (Iglewicz & Hoaglin, 1993)
```
median = middle value
MAD    = median(|xᵢ − median|)
z      = 0.6745 · (x − median) / MAD          flag if |z| > 3.5
```
**Why 0.6745?** For normally distributed data, half the values lie within ±0.6745σ of the
centre (0.6745 = Φ⁻¹(0.75)), so MAD ≈ 0.6745σ. Dividing by `MAD/0.6745` puts z on the usual
"number of standard deviations" scale. 3.5 is the cut-off Iglewicz and Hoaglin recommend.

**Worked example** (`test_robust_z_by_hand`): values 1, 2, 3, 4, 100.
median = 3; deviations 2, 1, 0, 1, 97 → MAD = 1; z(100) = 0.6745 × 97 = **65.4**.

## Method 2: IQR rule (Tukey's fences)
```
Q1, Q3   = 25th and 75th percentiles (linear interpolation, like numpy / Excel QUARTILE.INC)
IQR      = Q3 − Q1                      the width of the middle 50%
distance = (x − Q3)/IQR above the box, (Q1 − x)/IQR below it, 0 inside
flag if distance > 1.5
```
**Worked example** (`test_iqr_distance...`): 1..8 and 20 → Q1 = 3, Q3 = 7, IQR = 4;
20 is (20 − 7)/4 = **3.25** IQRs above the box.

## Combining them into one score
The two methods use different units, so each is divided by its own threshold first.
1.0 then means "exactly at the threshold" for either method:
```
r_z   = |z| / 3.5
r_iqr = distance / 1.5
score = (r_z + r_iqr) / 2              flag if score ≥ 1
```
Averaging lets one method carry a very strong case on its own. A borderline result from one
method isn't enough without some support from the other. `flagged_by` in the response says
which method crossed its own threshold.

### What "score ≥ 1" means, in σ
For normal data, Q1/Q3 = ∓0.6745σ and IQR = 1.349σ. For a point t standard deviations out:
```
r_z = t / 3.5      r_iqr = (t − 0.6745) / (1.349 × 1.5)
(r_z + r_iqr)/2 = 1   →   t ≈ 2.99
```
So the combined rule is roughly "beyond 3σ", about **0.27 %** of perfectly normal
invoices. `test_false_positive_rate_on_normal_data_is_about_three_sigma` checks this on
20,000 simulated amounts (observed rate must be within 0.15–0.45 %).

## Edge cases
| Case | What happens | Why |
|---|---|---|
| < 8 invoices in a group | `status: "insufficient_data"`, nothing flagged; UI lists it as "not checked" | Quartiles/median of a handful of numbers are noise. 8 gives two points per quartile. |
| MAD = 0 (over half the amounts identical, e.g. a fixed fee) | Use the mean absolute deviation around the median: σ ≈ 1.2533 × MeanAD | For normal data MeanAD = σ·√(2/π), so σ = √(π/2)·MeanAD ≈ 1.2533·MeanAD. |
| IQR = 0 | IQR rule abstains; score = r_z alone | "How many IQRs away" is undefined (division by 0). |
| Tight cluster (e.g. 600, 600, 605, 598…) | σ is floored at **5 % of the median** (`scale_method: "floor"`) | Without it, MAD = 2 makes a 10 EUR difference look like 3+ σ. A floor keeps flags to differences that matter in money. |
| All amounts identical | Nothing flagged | No deviation at all. |
| Decimal amounts from the DB | Converted to float for the maths | Fine for statistics; amounts themselves are stored exactly. |

## Results on the demo data
`seed_demo` plants two outliers in `demo_client`'s otherwise random invoices:

| Invoice | Score | Severity |
|---|---|---|
| 7,800 expense (typical ≈ 609) | 41.1 | Strong |
| 14,500 revenue (typical ≈ 1,745) | 22.4 | Strong |
| 872.15 expense | 1.3 | Borderline |
| 390.59 and 395.84 expenses | 1.1 | Borderline |

The planted outliers are found with huge margins. The three borderline flags are honest
consequences of the method, not bugs. The demo expenses are drawn from a normal
distribution with σ = 80, and on these 55 invoices the MAD estimates σ as 68.7, so a few
genuine ~3σ draws land just above 1. That's why the UI shows **severity** (≥ 2 "Strong",
1–2 "Borderline") instead of a bare yes/no. I didn't tune the threshold to make the demo
look cleaner.

## Limitations (what I would say in an interview)
- **Amounts only.** Doesn't look at dates, suppliers, duplicates or VAT. Flags "unusual
  amount," not fraud.
- **No trend or seasonality.** A business whose revenue doubles over two years will see its
  recent invoices drift towards the high side. A next step: score residuals from the
  Task 4 trend line, or compare only with the last N months.
- **Skewed amounts.** Invoice amounts are usually right-skewed. Scoring `log(amount)`
  would treat "3× larger" and "3× smaller" symmetrically. I kept raw amounts because they
  are easier to explain on a dashboard.
- **Computed on every request.** O(n log n) per group (sorting for the median), which is fine
  for thousands of invoices per client. For much more, cache per client and recompute on upload.
