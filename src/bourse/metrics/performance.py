"""Métriques de performance à partir d'une courbe d'equity et d'un journal de trades."""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

_TRADING_DAYS = 252


@dataclass(frozen=True)
class PerformanceReport:
    total_return: float       # rendement total (fraction, 0.25 = +25%)
    cagr: float               # rendement annualisé composé
    sharpe: float             # ratio de Sharpe annualisé (rf=0)
    max_drawdown: float       # drawdown maximal (fraction négative)
    volatility: float         # vol annualisée des rendements journaliers
    num_trades: int           # nombre de positions fermées
    win_rate: float           # fraction de trades gagnants
    final_equity: float

    def as_dict(self) -> dict:
        return asdict(self)


def _max_drawdown(equity: pd.Series) -> float:
    running_max = equity.cummax()
    drawdown = equity / running_max - 1.0
    return float(drawdown.min())


def compute_performance(
    equity_curve: pd.Series,
    trades: pd.DataFrame,
    initial_capital: float,
) -> PerformanceReport:
    equity = equity_curve.astype(float)
    final_equity = float(equity.iloc[-1])
    total_return = final_equity / initial_capital - 1.0

    # Annualisation basée sur le nombre de jours effectifs.
    n_days = len(equity)
    years = max(n_days / _TRADING_DAYS, 1e-9)
    cagr = (final_equity / initial_capital) ** (1.0 / years) - 1.0 if final_equity > 0 else -1.0

    daily_ret = equity.pct_change().dropna()
    vol = float(daily_ret.std(ddof=1) * np.sqrt(_TRADING_DAYS)) if len(daily_ret) > 1 else 0.0
    if len(daily_ret) > 1 and daily_ret.std(ddof=1) > 0:
        sharpe = float(daily_ret.mean() / daily_ret.std(ddof=1) * np.sqrt(_TRADING_DAYS))
    else:
        sharpe = 0.0

    max_dd = _max_drawdown(equity)

    # Trades gagnants : lignes CLOSE avec pnl > 0.
    if not trades.empty and "pnl" in trades.columns:
        closes = trades[trades["action"] == "CLOSE"]
        num_trades = len(closes)
        wins = int((closes["pnl"] > 0).sum())
        win_rate = wins / num_trades if num_trades else 0.0
    else:
        num_trades = 0
        win_rate = 0.0

    return PerformanceReport(
        total_return=total_return,
        cagr=cagr,
        sharpe=sharpe,
        max_drawdown=max_dd,
        volatility=vol,
        num_trades=num_trades,
        win_rate=win_rate,
        final_equity=final_equity,
    )


def format_report(report: PerformanceReport) -> str:
    """Rendu texte lisible du rapport de performance."""
    lines = [
        "=== Performance du backtest ===",
        f"  Capital final       : {report.final_equity:,.2f}",
        f"  Rendement total     : {report.total_return:+.2%}",
        f"  CAGR                : {report.cagr:+.2%}",
        f"  Volatilité (ann.)   : {report.volatility:.2%}",
        f"  Sharpe (ann., rf=0) : {report.sharpe:.2f}",
        f"  Max drawdown        : {report.max_drawdown:.2%}",
        f"  Nombre de trades    : {report.num_trades}",
        f"  Taux de réussite    : {report.win_rate:.2%}",
    ]
    return "\n".join(lines)
