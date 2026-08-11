"""Harnais de comparaison : lance plusieurs stratégies + benchmark sur les mêmes
données, tabule les métriques et superpose les courbes d'equity.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from ..data.base import OptionPricer
from ..data.vol_model import VolModel
from ..metrics.performance import compute_performance
from ..strategies.registry import build_strategy
from .costs import CostModel
from .engine import BacktestEngine, BacktestResult

BENCHMARK = "buy_and_hold"


@dataclass
class ComparisonOutput:
    summary: pd.DataFrame                 # une ligne par stratégie, indexée par nom
    equity_curves: dict[str, pd.Series]   # nom -> courbe d'equity
    benchmark_return: float


def run_comparison(
    *,
    bars: pd.DataFrame,
    symbol: str,
    strategy_specs: list[dict],
    pricer: OptionPricer,
    vol_model: VolModel,
    cost_model: CostModel,
    initial_capital: float,
    risk_free_rate: float = 0.04,
    dividend_yield: float = 0.0,
) -> ComparisonOutput:
    """`strategy_specs` : liste de {name, params}. Le benchmark buy-and-hold est
    ajouté automatiquement s'il n'est pas déjà présent."""
    names = [s["name"] for s in strategy_specs]
    specs = list(strategy_specs)
    if BENCHMARK not in names:
        specs.append({"name": BENCHMARK, "params": {}})

    results: dict[str, BacktestResult] = {}
    for spec in specs:
        strategy = build_strategy(spec["name"], spec.get("params"))
        engine = BacktestEngine(
            pricer=pricer,
            vol_model=vol_model,
            strategy=strategy,
            cost_model=cost_model,
            initial_capital=initial_capital,
            risk_free_rate=risk_free_rate,
            dividend_yield=dividend_yield,
        )
        results[spec["name"]] = engine.run(bars, symbol)

    benchmark_return = compute_performance(
        results[BENCHMARK].equity_curve, results[BENCHMARK].trades, initial_capital
    ).total_return

    rows = {}
    equity_curves = {}
    for name, res in results.items():
        perf = compute_performance(res.equity_curve, res.trades, initial_capital)
        d = perf.as_dict()
        d["excess_vs_benchmark"] = perf.total_return - benchmark_return
        rows[name] = d
        equity_curves[name] = res.equity_curve

    summary = pd.DataFrame(rows).T
    # Ordre : benchmark en dernier, le reste par rendement décroissant.
    others = summary.drop(index=BENCHMARK).sort_values("total_return", ascending=False)
    summary = pd.concat([others, summary.loc[[BENCHMARK]]])
    return ComparisonOutput(
        summary=summary, equity_curves=equity_curves, benchmark_return=benchmark_return
    )


def format_summary(output: ComparisonOutput) -> str:
    cols = ["total_return", "cagr", "sharpe", "sortino", "max_drawdown", "excess_vs_benchmark"]
    df = output.summary[cols].copy()
    pct = ["total_return", "cagr", "max_drawdown", "excess_vs_benchmark"]
    for c in pct:
        df[c] = df[c].map(lambda x: f"{x:+.1%}")
    for c in ["sharpe", "sortino"]:
        df[c] = df[c].map(lambda x: f"{x:.2f}")
    df = df.rename(
        columns={
            "total_return": "Rdt",
            "cagr": "CAGR",
            "sharpe": "Sharpe",
            "sortino": "Sortino",
            "max_drawdown": "MaxDD",
            "excess_vs_benchmark": "vs B&H",
        }
    )
    return df.to_string()


def save_comparison_plot(output: ComparisonOutput, path) -> None:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return
    fig, ax = plt.subplots(figsize=(11, 6))
    for name, curve in output.equity_curves.items():
        style = "--" if name == BENCHMARK else "-"
        lw = 2.5 if name == BENCHMARK else 1.5
        curve.plot(ax=ax, label=name, linestyle=style, linewidth=lw)
    ax.set_title("Comparaison des stratégies vs buy-and-hold")
    ax.set_xlabel("Date")
    ax.set_ylabel("Equity (USD)")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=100)
    plt.close(fig)
