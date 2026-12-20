"""Forecast monthly totals with a least-squares trend line, and measure it.

numpy is used only for array arithmetic; the regression is written out from
its closed-form formulas so every step can be explained. See
docs/cash-flow-forecast.md.

Model
-----
Months are numbered t = 0, 1, ..., n-1 and y[t] is that month's total.
We fit the straight line  y = a + b*t  that minimises the sum of squared
errors  sum (y_t - a - b*t)^2. Setting both partial derivatives to zero
gives the "normal equations", whose solution is

    b = sum((t - t_mean) * (y - y_mean)) / sum((t - t_mean)^2)   (slope)
    a = y_mean - b * t_mean                                        (intercept)

The forecast for a future month t0 is a + b*t0.

Uncertainty
-----------
s = sqrt(SSE / (n - 2)) is the residual standard deviation (n - 2 because
two parameters were estimated). The approximate 95% prediction interval is

    a + b*t0  +/-  1.96 * s * sqrt(1 + 1/n + (t0 - t_mean)^2 / Sxx)

The "1" is the month's own noise; the other two terms are the uncertainty
in the fitted line, which grows the further t0 is from the data. 1.96 is
the normal approximation (a t-distribution would be slightly wider for
small n; it would need scipy, which we avoid).

Totals cannot be negative, so forecasts and lower bounds are clamped at 0.

Baseline and backtest
---------------------
The naive forecast is "every future month equals the last month". A model
is only worth showing if it beats that. The backtest uses a rolling origin:
for every cut-off k >= min_train, fit on y[:k], forecast k, k+1, ...
(up to `horizon` months, as far as data exists), and compare with what
actually happened. MAE = mean |error|, RMSE = sqrt(mean error^2) (punishes
large misses more). skill = 1 - MAE_model / MAE_naive: > 0 means the trend
line beats the baseline.
"""
from dataclasses import dataclass, field

import numpy as np

MIN_MONTHS = 3        # fewer points than this: no meaningful line
MIN_TRAIN = 6         # backtest fits need at least this much history
Z_95 = 1.96


@dataclass
class LinearFit:
    intercept: float
    slope: float
    residual_std: float
    n: int
    t_mean: float
    sxx: float

    def predict(self, t):
        return self.intercept + self.slope * np.asarray(t, dtype=float)

    def interval_half_width(self, t):
        t = np.asarray(t, dtype=float)
        if self.n <= 2 or self.sxx == 0:
            return np.zeros_like(t)
        return Z_95 * self.residual_std * np.sqrt(1 + 1 / self.n + (t - self.t_mean) ** 2 / self.sxx)


def fit_linear(y):
    """Least-squares line through (t, y) with t = 0..n-1."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        raise ValueError('need at least one value')
    t = np.arange(n, dtype=float)
    t_mean, y_mean = t.mean(), y.mean()
    sxx = float(np.sum((t - t_mean) ** 2))
    if sxx == 0:                         # a single point: flat line through it
        return LinearFit(float(y_mean), 0.0, 0.0, n, float(t_mean), 0.0)
    slope = float(np.sum((t - t_mean) * (y - y_mean)) / sxx)
    intercept = float(y_mean - slope * t_mean)
    residuals = y - (intercept + slope * t)
    residual_std = float(np.sqrt(np.sum(residuals ** 2) / (n - 2))) if n > 2 else 0.0
    return LinearFit(intercept, slope, residual_std, n, float(t_mean), sxx)


def forecast_linear(y, horizon):
    """List of {'value', 'lower', 'upper'} for the next `horizon` months."""
    fit = fit_linear(y)
    future = np.arange(len(y), len(y) + horizon, dtype=float)
    centre = fit.predict(future)
    half = fit.interval_half_width(future)
    return [
        {'value': max(0.0, float(c)), 'lower': max(0.0, float(c - h)), 'upper': max(0.0, float(c + h))}
        for c, h in zip(centre, half)
    ], fit


def forecast_naive(y, horizon):
    return [float(y[-1])] * horizon


def _mae(errors):
    return float(np.mean(np.abs(errors)))


def _rmse(errors):
    return float(np.sqrt(np.mean(np.square(errors))))


def backtest(y, horizon=3, min_train=MIN_TRAIN):
    """Rolling-origin backtest of the trend line vs the naive baseline."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n < min_train + 1:
        return {'status': 'insufficient_history', 'n_points': 0}

    model_errors, naive_errors = [], []
    for k in range(min_train, n):                 # k = number of months used to fit
        train = y[:k]
        steps = min(horizon, n - k)
        model_pred, _ = forecast_linear(train, steps)
        naive_pred = forecast_naive(train, steps)
        for h in range(steps):
            actual = y[k + h]
            model_errors.append(model_pred[h]['value'] - actual)
            naive_errors.append(naive_pred[h] - actual)

    mae_model, mae_naive = _mae(model_errors), _mae(naive_errors)
    return {
        'status': 'ok',
        'n_points': len(model_errors),
        'mae_model': mae_model,
        'rmse_model': _rmse(model_errors),
        'mae_naive': mae_naive,
        'rmse_naive': _rmse(naive_errors),
        'skill': None if mae_naive == 0 else 1 - mae_model / mae_naive,
        'better': 'model' if mae_model < mae_naive else 'naive',
    }


@dataclass
class SeriesForecast:
    status: str                       # "ok" or "insufficient_data"
    n: int
    forecast: list = field(default_factory=list)
    naive: list = field(default_factory=list)
    slope: float | None = None
    intercept: float | None = None
    residual_std: float | None = None
    backtest: dict = field(default_factory=dict)


def forecast_series(y, horizon=3, min_train=MIN_TRAIN):
    """Everything the API needs for one monthly series."""
    y = [float(v) for v in y]
    if len(y) < MIN_MONTHS:
        return SeriesForecast(status='insufficient_data', n=len(y))
    points, fit = forecast_linear(y, horizon)
    return SeriesForecast(
        status='ok', n=len(y), forecast=points, naive=forecast_naive(y, horizon),
        slope=fit.slope, intercept=fit.intercept, residual_std=fit.residual_std,
        backtest=backtest(y, horizon, min_train),
    )
