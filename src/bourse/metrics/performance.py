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
    sortino: float            # Sharpe pénalisant seulement la volatilité baissière
    calmar: float             # CAGR / |max drawdown|
    max_drawdown: float       # drawdown maximal (fraction négative)
    volatility: float         # vol annualisée des rendements journaliers
    num_trades: int           # nombre de trades fermés
    win_rate: float           # fraction de trades gagnants
    profit_factor: float      # somme des gains / |somme des pertes|
    avg_win: float            # gain moyen (USD)
    avg_loss: float           # perte moyenne (USD)
    final_equity: float

    def as_dict(self) -> dict:
        return asdict(self)


def _max_drawdown(equity: pd.Series) -> float:
    running_max = equity.cummax()
    return float((equity / running_max - 1.0).min())


def compute_performance(
    equity_curve: pd.Series,
    trades: pd.DataFrame,
    initial_capital: float,
) -> PerformanceReport:
    equity = equity_curve.astype(float)
    final_equity = float(equity.iloc[-1])
    total_return = final_equity / initial_capital - 1.0

    n_days = len(equity)
    years = max(n_days / _TRADING_DAYS, 1e-9)
    cagr = (final_equity / initial_capital) ** (1.0 / years) - 1.0 if final_equity > 0 else -1.0

    daily_ret = equity.pct_change().dropna()
    if len(daily_ret) > 1 and daily_ret.std(ddof=1) > 0:
        std = daily_ret.std(ddof=1)
        vol = float(std * np.sqrt(_TRADING_DAYS))
        sharpe = float(daily_ret.mean() / std * np.sqrt(_TRADING_DAYS))
        downside = daily_ret[daily_ret < 0]
        dstd = downside.std(ddof=1) if len(downside) > 1 else 0.0
        sortino = float(daily_ret.mean() / dstd * np.sqrt(_TRADING_DAYS)) if dstd > 0 else 0.0
    else:
        vol = sharpe = sortino = 0.0

    max_dd = _max_drawdown(equity)
    calmar = float(cagr / abs(max_dd)) if max_dd < 0 else 0.0

    num_trades = win_rate = profit_factor = avg_win = avg_loss = 0
    if not trades.empty and "pnl" in trades.columns:
        closes = trades[trades["action"] == "CLOSE"].copy()
        pnls = closes["pnl"].dropna()
        num_trades = len(pnls)
        if num_trades:
            wins = pnls[pnls > 0]
            losses = pnls[pnls < 0]
            win_rate = len(wins) / num_trades
            gains = float(wins.sum())
            loss_abs = float(-losses.sum())
            profit_factor = gains / loss_abs if loss_abs > 0 else float("inf")
            avg_win = float(wins.mean()) if len(wins) else 0.0
            avg_loss = float(losses.mean()) if len(losses) else 0.0

    return PerformanceReport(
        total_return=total_return,
        cagr=cagr,
        sharpe=sharpe,
        sortino=sortino,
        calmar=calmar,
        max_drawdown=max_dd,
        volatility=vol,
        num_trades=num_trades,
        win_rate=win_rate,
        profit_factor=profit_factor,
        avg_win=avg_win,
        avg_loss=avg_loss,
        final_equity=final_equity,
    )


def format_report(report: PerformanceReport, benchmark_return: float | None = None) -> str:
    """Rendu texte lisible ; si `benchmark_return` fourni, affiche l'excédent."""
    lines = [
        "=== Performance du backtest ===",
        f"  Capital final       : {report.final_equity:,.2f}",
        f"  Rendement total     : {report.total_return:+.2%}",
        f"  CAGR                : {report.cagr:+.2%}",
        f"  Volatilité (ann.)   : {report.volatility:.2%}",
        f"  Sharpe (ann.)       : {report.sharpe:.2f}",
        f"  Sortino (ann.)      : {report.sortino:.2f}",
        f"  Calmar              : {report.calmar:.2f}",
        f"  Max drawdown        : {report.max_drawdown:.2%}",
        f"  Trades / win rate   : {report.num_trades} / {report.win_rate:.2%}",
        f"  Profit factor       : {report.profit_factor:.2f}",
    ]
    if benchmark_return is not None:
        excess = report.total_return - benchmark_return
        lines.append(f"  vs buy-and-hold     : {excess:+.2%} ({report.total_return:+.2%} "
                     f"vs {benchmark_return:+.2%})")
    return "\n".join(lines)
