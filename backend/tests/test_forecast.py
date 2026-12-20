"""Unit tests for core/forecast.py. Expected numbers are worked by hand."""
import math
import random

import numpy as np
import pytest

from core.forecast import (
    MIN_MONTHS, backtest, fit_linear, forecast_linear, forecast_naive, forecast_series,
)


# --- least squares -------------------------------------------------------------

def test_fit_by_hand():
    # t = 0..4, y = 2,4,5,4,5 ; t_mean = 2, y_mean = 4
    # sum((t-2)(y-4)) = (-2)(-2) + (-1)(0) + 0 + (1)(0) + (2)(1) = 6 ; Sxx = 10
    # slope = 0.6 ; intercept = 4 - 0.6*2 = 2.8
    # fitted 2.8, 3.4, 4.0, 4.6, 5.2 -> residuals -0.8, 0.6, 1.0, -0.6, -0.2
    # SSE = 2.4 ; s = sqrt(2.4 / 3) = 0.8944
    fit = fit_linear([2, 4, 5, 4, 5])

    assert fit.slope == pytest.approx(0.6)
    assert fit.intercept == pytest.approx(2.8)
    assert fit.residual_std == pytest.approx(math.sqrt(0.8))


def test_fit_matches_numpy_polyfit():
    # Cross-check the hand-written formulas against numpy's own solver.
    rng = random.Random(7)
    y = [100 + 3 * t + rng.gauss(0, 5) for t in range(24)]

    slope, intercept = np.polyfit(np.arange(24), y, 1)
    fit = fit_linear(y)

    assert fit.slope == pytest.approx(slope)
    assert fit.intercept == pytest.approx(intercept)


def test_perfect_line_is_forecast_exactly_with_zero_width_band():
    points, fit = forecast_linear([100, 110, 120, 130, 140], horizon=3)

    assert [p['value'] for p in points] == pytest.approx([150, 160, 170])
    assert all(p['lower'] == p['value'] == p['upper'] for p in points)
    assert fit.residual_std == 0


def test_band_widens_further_into_the_future():
    rng = random.Random(1)
    y = [1000 + 20 * t + rng.gauss(0, 50) for t in range(12)]

    points, _ = forecast_linear(y, horizon=3)
    widths = [p['upper'] - p['lower'] for p in points]

    assert widths[0] < widths[1] < widths[2]


def test_falling_trend_is_clamped_at_zero():
    points, fit = forecast_linear([300, 200, 100, 50], horizon=3)

    assert fit.slope < 0
    assert all(p['value'] >= 0 and p['lower'] >= 0 for p in points)
    assert points[-1]['value'] == 0


def test_single_value_gives_a_flat_line():
    fit = fit_linear([42])
    assert (fit.slope, fit.intercept, fit.residual_std) == (0.0, 42.0, 0.0)


def test_naive_repeats_the_last_month():
    assert forecast_naive([5, 9, 7], 3) == [7.0, 7.0, 7.0]


# --- backtest ------------------------------------------------------------------

def test_backtest_by_hand():
    # y = 10, 20, ..., 80 ; min_train = 6, horizon = 3
    # cut-off k=6: fit 10..60 -> predicts 70, 80 (actual 70, 80) ; naive 60, 60
    # cut-off k=7: fit 10..70 -> predicts 80        (actual 80)  ; naive 70
    # model errors 0, 0, 0 ; naive errors -10, -20, -10
    # naive MAE = 40/3 = 13.33 ; naive RMSE = sqrt((100 + 400 + 100) / 3) = 14.14
    result = backtest([10, 20, 30, 40, 50, 60, 70, 80], horizon=3, min_train=6)

    assert result['n_points'] == 3
    assert result['mae_model'] == pytest.approx(0)
    assert result['mae_naive'] == pytest.approx(40 / 3)
    assert result['rmse_naive'] == pytest.approx(math.sqrt(200))
    assert result['skill'] == pytest.approx(1.0)
    assert result['better'] == 'model'


def test_backtest_never_peeks_at_the_future():
    # If the fit used the month it is predicting, a spike in that month would
    # be partly "predicted". The spike's error must equal spike - trend.
    y = [100.0] * 8 + [1000.0]
    result = backtest(y, horizon=1, min_train=8)

    assert result['n_points'] == 1
    assert result['mae_model'] == pytest.approx(900)


def test_naive_wins_on_a_random_walk():
    # A random walk has no trend to find; "same as last month" is the best
    # simple guess, and the backtest should say so honestly.
    rng = random.Random(11)
    y, level = [], 1000.0
    for _ in range(36):
        level += rng.gauss(0, 100)
        y.append(level)

    assert backtest(y, horizon=3)['better'] == 'naive'


def test_trend_beats_naive_on_trending_noisy_data():
    rng = random.Random(5)
    y = [1000 + 60 * t + rng.gauss(0, 40) for t in range(24)]

    result = backtest(y, horizon=3)

    assert result['better'] == 'model'
    assert result['skill'] > 0.3


def test_backtest_needs_enough_history():
    assert backtest([1, 2, 3, 4, 5, 6], horizon=3, min_train=6)['status'] == 'insufficient_history'


# --- series wrapper ------------------------------------------------------------

def test_too_few_months_is_insufficient_data():
    result = forecast_series([100] * (MIN_MONTHS - 1))

    assert result.status == 'insufficient_data'
    assert result.forecast == []


def test_short_series_forecasts_but_skips_backtest():
    result = forecast_series([100, 120, 140, 160], horizon=3)

    assert result.status == 'ok'
    assert [p['value'] for p in result.forecast] == pytest.approx([180, 200, 220])
    assert result.backtest['status'] == 'insufficient_history'


def test_all_zero_series():
    result = forecast_series([0] * 10)

    assert [p['value'] for p in result.forecast] == [0, 0, 0]
    assert result.backtest['skill'] is None   # naive MAE is 0: skill undefined
