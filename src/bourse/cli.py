"""Point d'entrée en ligne de commande.

    # Backtest d'une seule stratégie :
    python -m bourse.cli backtest --config config/config.example.yaml

    # Comparaison de plusieurs stratégies + benchmark buy-and-hold :
    python -m bourse.cli compare --config config/config.example.yaml
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import yaml

from .backtest.comparison import format_summary, run_comparison, save_comparison_plot
from .backtest.costs import CostModel
from .backtest.engine import BacktestEngine
from .data.base import UnderlyingDataProvider
from .data.bs_pricer import BlackScholesPricer
from .data.vol_model import build_vol_model
from .metrics.performance import compute_performance, format_report
from .strategies.registry import build_strategy


def _build_data_provider(source: str) -> UnderlyingDataProvider:
    if source == "synthetic":
        from .data.synthetic_data import SyntheticDataProvider

        return SyntheticDataProvider()
    if source == "yfinance":
        from .data.yfinance_data import YFinanceDataProvider

        return YFinanceDataProvider()
    if source == "ibkr":
        from .data.ibkr_data import IBKRDataProvider

        return IBKRDataProvider(
            host=os.environ.get("IBKR_HOST", "127.0.0.1"),
            port=int(os.environ.get("IBKR_PORT", "7497")),
            client_id=int(os.environ.get("IBKR_CLIENT_ID", "1")),
        )
    raise ValueError(
        f"data_source inconnu : {source!r} (attendu 'synthetic', 'yfinance' ou 'ibkr')"
    )


def _load(config_path: str) -> dict:
    try:
        from dotenv import load_dotenv

        load_dotenv()
    except ImportError:
        pass
    return yaml.safe_load(Path(config_path).read_text())


def _get_bars(cfg: dict, split: str | None):
    provider = _build_data_provider(cfg.get("data_source", "yfinance"))
    print(f"Récupération des données {cfg['symbol']} ({cfg['start']} -> {cfg['end']})...")
    bars = provider.get_bars(cfg["symbol"], cfg["start"], cfg["end"])
    if split:
        import pandas as pd

        before = bars.loc[: pd.Timestamp(split)]
        after = bars.loc[pd.Timestamp(split):]
        print(f"  Split {split} : in-sample={len(before)} barres, out-of-sample={len(after)}.")
    print(f"  {len(bars)} barres récupérées.")
    return bars


def _common_engine_kwargs(cfg: dict) -> dict:
    return dict(
        pricer=BlackScholesPricer(),
        vol_model=build_vol_model(cfg),
        cost_model=CostModel(**cfg.get("costs", {})),
        initial_capital=float(cfg["initial_capital"]),
        risk_free_rate=float(cfg.get("risk_free_rate", 0.04)),
        dividend_yield=float(cfg.get("dividend_yield", 0.0)),
    )


def run_backtest(config_path: str, output_dir: str | None, split: str | None) -> None:
    cfg = _load(config_path)
    bars = _get_bars(cfg, split)

    strat_cfg = cfg["strategy"]
    engine = BacktestEngine(
        strategy=build_strategy(strat_cfg["name"], strat_cfg.get("params")),
        **_common_engine_kwargs(cfg),
    )
    print("Lancement du backtest...")
    result = engine.run(bars, cfg["symbol"])
    report = compute_performance(result.equity_curve, result.trades, result.initial_capital)
    print("\n" + format_report(report))

    out = Path(output_dir or "output")
    out.mkdir(parents=True, exist_ok=True)
    result.equity_curve.to_csv(out / "equity_curve.csv")
    if not result.trades.empty:
        result.trades.to_csv(out / "trades.csv", index=False)
    print(f"\nSorties écrites dans : {out.resolve()}/")


def run_compare(config_path: str, output_dir: str | None, split: str | None) -> None:
    cfg = _load(config_path)
    bars = _get_bars(cfg, split)

    specs = cfg.get("strategies")
    if not specs:
        raise ValueError("La config doit contenir une liste `strategies` pour `compare`.")

    print("Comparaison en cours...")
    output = run_comparison(bars=bars, symbol=cfg["symbol"], strategy_specs=specs,
                            **_common_engine_kwargs(cfg))
    print("\n=== Comparaison des stratégies (benchmark = buy_and_hold) ===")
    print(format_summary(output))

    out = Path(output_dir or "output")
    out.mkdir(parents=True, exist_ok=True)
    output.summary.to_csv(out / "summary.csv")
    save_comparison_plot(output, out / "comparison.png")
    print(f"\nSorties écrites dans : {out.resolve()}/")


def main() -> None:
    parser = argparse.ArgumentParser(prog="bourse", description="Backtesting d'options")
    sub = parser.add_subparsers(dest="command", required=True)

    for name, help_text in [
        ("backtest", "Backtester une seule stratégie"),
        ("compare", "Comparer plusieurs stratégies + benchmark buy-and-hold"),
    ]:
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--config", required=True, help="Fichier YAML de configuration")
        p.add_argument("--output", default=None, help="Répertoire de sortie (défaut: ./output)")
        p.add_argument("--split", default=None, help="Date in-sample/out-of-sample (YYYY-MM-DD)")

    args = parser.parse_args()
    if args.command == "backtest":
        run_backtest(args.config, args.output, args.split)
    elif args.command == "compare":
        run_compare(args.config, args.output, args.split)


if __name__ == "__main__":
    main()
