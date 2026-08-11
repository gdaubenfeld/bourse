"""Tests des métriques de performance sur des séries connues."""

import numpy as np
import pandas as pd

from bourse.metrics.performance import compute_performance


def _dates(n):
    return pd.date_range("2020-01-01", periods=n, freq="B")


def test_total_return():
    equity = pd.Series([100.0, 110.0, 120.0], index=_dates(3))
    trades = pd.DataFrame()
    report = compute_performance(equity, trades, initial_capital=100.0)
    assert abs(report.total_return - 0.20) < 1e-9
    assert report.final_equity == 120.0


def test_max_drawdown():
    # Monte à 120 puis chute à 90 -> drawdown = 90/120 - 1 = -0.25
    equity = pd.Series([100.0, 120.0, 90.0, 100.0], index=_dates(4))
    report = compute_performance(equity, pd.DataFrame(), initial_capital=100.0)
    assert abs(report.max_drawdown - (-0.25)) < 1e-9


def test_win_rate():
    trades = pd.DataFrame(
        [
            {"action": "OPEN", "pnl": np.nan},
            {"action": "CLOSE", "pnl": 50.0},
            {"action": "CLOSE", "pnl": -20.0},
            {"action": "CLOSE", "pnl": 10.0},
        ]
    )
    equity = pd.Series([100.0, 140.0], index=_dates(2))
    report = compute_performance(equity, trades, initial_capital=100.0)
    assert report.num_trades == 3
    assert abs(report.win_rate - 2 / 3) < 1e-9


def test_flat_equity_zero_sharpe():
    equity = pd.Series([100.0] * 10, index=_dates(10))
    report = compute_performance(equity, pd.DataFrame(), initial_capital=100.0)
    assert report.sharpe == 0.0
    assert report.volatility == 0.0
