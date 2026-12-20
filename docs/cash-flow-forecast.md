# Task 4: cash-flow forecast

**Endpoint:** `GET /api/invoices/forecast/` (optional `?client=<id>`, `?months=1..12` (default 3), `?exclude_outliers=true|false` (default true))
**Code:** `backend/core/forecast.py` (maths, numpy arithmetic only), `backend/invoices/forecasting.py`
(database → monthly series → JSON), `frontend/src/components/ForecastPanel.js`, `frontend/src/utils/forecastChart.js`
**Tests:** `tests/test_forecast.py` (15 unit tests), `tests/test_forecast_endpoint.py` (16), `forecastChart.test.js` (9)

## The question
"Roughly how much will this client invoice and spend over the next three months?"
For each visible client there are two series, monthly **revenue** and monthly **expenses**.
Each one is forecast separately, and the net cash flow is revenue minus expenses.

## Step 1: turn invoices into monthly totals
- Sum the invoice amounts per calendar month (`TruncMonth` + `Sum` in one SQL query).
- **Months with no invoices count as 0.** No invoices means no money that month, so skipping the month would invent a smoother history than really happened.
- **The current month is left out.** On 20 December, December is two-thirds over, so its total would look like a sudden drop and pull the trend down. History ends at the last complete month, and the forecast starts with the current month.
- **One-offs are left out (by default).** Invoices that the Task 3 detector rates "strong" (score ≥ 2) are removed before fitting and listed in the response, so nothing disappears silently. See "Why exclude outliers" below. `?exclude_outliers=false` turns this off.

## Step 2: fit a straight line by least squares
Number the months t = 0, 1, …, n−1 and fit `y = a + b·t`, choosing a and b to minimise
the sum of squared errors `Σ (yₜ − a − b·t)²`. Setting both derivatives to zero gives:
```
b = Σ (t − t̄)(y − ȳ) / Σ (t − t̄)²       (slope: change per month)
a = ȳ − b · t̄                            (intercept)
```
The forecast for a future month t₀ is `a + b·t₀`. The formulas are written out in
`fit_linear()`, and a test checks them against `numpy.polyfit`.

**Worked example** (`test_fit_by_hand`): y = 2, 4, 5, 4, 5.
t̄ = 2, ȳ = 4; Σ(t−t̄)(y−ȳ) = 4 + 0 + 0 + 0 + 2 = 6; Σ(t−t̄)² = 10 → **b = 0.6, a = 2.8**.
The next month (t = 5) is forecast as 2.8 + 0.6 × 5 = **5.8**.

**Why a straight line?** It's the simplest model that can express "growing" or "shrinking".
It has two numbers you can say out loud ("about +48 a month") and fits in a few lines of
numpy. Exponential smoothing was the alternative. It adapts better to level shifts, but
it needs a smoothing parameter to tune, and "slope per month" is easier to explain.

## Step 3: how uncertain is it?
```
s         = √( Σ residual² / (n − 2) )                         residual standard deviation
interval  = forecast ± 1.96 · s · √( 1 + 1/n + (t₀ − t̄)² / Σ(t − t̄)² )
```
- **n − 2:** two parameters were estimated from the data, so two degrees of freedom are used up.
- **Inside the square root:** the `1` is the month's own random noise; `1/n` is uncertainty in the line's height; the last term is uncertainty in its slope. That last term grows the further t₀ is from the middle of the data, so **the band widens each month ahead**, and a test checks this.
- **1.96:** the normal-distribution 95% value. A Student-t value would be slightly wider for short histories, but needs scipy, which I avoided.
- **Worked example:** for the series above, s = 0.894 and month 5 gets 5.8 ± 2.54, i.e. **[3.26, 8.34]**.
- **Floor at zero:** totals can't be negative, so forecasts and lower bounds are clamped at 0 (a falling trend can't predict negative revenue).

## Step 4: is it any good? (the backtest)
A forecast is only useful if it beats something trivial. The **naive baseline** is "every
future month equals the last month". The **rolling-origin backtest** replays history:
```
for each cut-off k = 6, 7, …, n−1:
    fit on months [0, k)  (nothing after k is visible)
    forecast months k, k+1, k+2  (as far as data exists)
    record   error = forecast − actual   for the trend line and the baseline
MAE   = mean |error|                 (typical miss, in money)
RMSE  = √ mean(error²)               (punishes big misses more)
skill = 1 − MAE_trend / MAE_naive    (> 0: the trend line beats the baseline)
```
**Worked example** (`test_backtest_by_hand`): y = 10, 20, …, 80, a perfect line.
The trend line makes zero error. The naive errors are −10, −20 and −10, so naive MAE = 13.33 and RMSE = 14.14.

Two tests keep it honest:
- **No peeking:** a spike in the last month produces the full error (spike − trend), proving the model never saw the month it predicts.
- **Naive can win:** on a random walk (no real trend), the backtest reports that the naive baseline is better. The UI then says "treat the trend with caution" instead of hiding it.

## Why exclude outliers
Least squares **squares** every error, so one huge invoice dominates the fit. On the demo data:

| demo_client | with one-offs | one-offs excluded |
|---|---|---|
| Revenue residual sd | 3,568 | **152** |
| Revenue next month (95% range) | 4,776 (0 – 12,618) | **3,923 (3,589 – 4,258)** |
| Revenue backtest skill | −0.37 (naive wins) | **+0.18 (trend wins)** |
| Expense residual sd | 1,922 | **167** |
| Expense backtest skill | +0.23 | **+0.25** |

A one-off (the planted 14,500 revenue and 7,800 expense invoices) is by definition not
expected to repeat, so it shouldn't shape the forecast. Only **strong** anomalies (score ≥ 2)
are removed. Borderline ones stay in, because removing ordinary invoices would bias the totals down.

## Results on the demo data
The seed's true trends are known, which makes it possible to check the fit:

| Series | True slope (from `seed_demo`) | Fitted slope | Standard error of the slope |
|---|---|---|---|
| Revenue | +60 / month (2 invoices × +30) | **+48.4** | ≈ 7.5 |
| Expenses | 0 (constant mean of 600 × 3) | **+5.0** | ≈ 8.3 |

Standard error = s / √Σ(t − t̄)² = 152 / √408 for revenue. Both estimates are within
two standard errors of the truth: with 17 noisy months the slope is only known to about ±15
per month, which is exactly what the prediction band is accounting for. Next month (December 2026): revenue ≈ 3,923, expenses ≈ 1,869,
net ≈ +2,054. The trend beats the naive baseline in the backtest by 18% for revenue
and 25% for expenses.

## Limitations (what I would say in an interview)
- **A straight line goes on forever.** It works for a few months; over a year it will overshoot any growth that levels off. That's why the horizon is capped at 12 and defaults to 3.
- **No seasonality.** A business with a busy December would need a seasonal term (e.g. month-of-year averages) and at least two years of history to estimate it.
- **Invoice dates, not payment dates.** "Cash flow" here means invoiced amounts. Real cash arrives when invoices are paid; the model has no payment data.
- **Gaussian interval.** The ±1.96·s band assumes roughly normal, independent residuals. Monthly totals can be skewed or autocorrelated, so read the band as a guide, not a guarantee.
- **Short histories.** At least 3 months are needed to forecast and 7 to backtest; below that the API says so instead of guessing.
