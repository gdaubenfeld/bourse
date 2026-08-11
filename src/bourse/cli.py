"""Point d'entrée en ligne de commande : lance un backtest depuis un fichier YAML.

    python -m bourse.cli backtest --config config/config.example.yaml
    # ou, après `pip install -e .` :
    bourse backtest --config config/config.example.yaml
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import yaml

from .backtest.costs import CostModel
from .backtest.engine import BacktestEngine
from .data.base import UnderlyingDataProvider
from .data.bs_pricer import BlackScholesPricer
from .metrics.performance import compute_performance, format_report
from .strategies.long_call import LongCallStrategy

_STRATEGIES = {
    "long_call": LongCallStrategy,
}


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


def _build_strategy(cfg: dict):
    strat_cfg = cfg["strategy"]
    name = strat_cfg["name"]
    if name not in _STRATEGIES:
        raise ValueError(f"Stratégie inconnue : {name!r}. Connues : {list(_STRATEGIES)}")
    return _STRATEGIES[name](**strat_cfg.get("params", {}))


def run_backtest(config_path: str, output_dir: str | None = None) -> None:
    # Charge .env si présent (secrets IBKR).
    try:
        from dotenv import load_dotenv

        load_dotenv()
    except ImportError:
        pass

    cfg = yaml.safe_load(Path(config_path).read_text())

    provider = _build_data_provider(cfg.get("data_source", "yfinance"))
    print(f"Récupération des données {cfg['symbol']} ({cfg['start']} -> {cfg['end']})...")
    bars = provider.get_bars(cfg["symbol"], cfg["start"], cfg["end"])
    print(f"  {len(bars)} barres récupérées.")

    cost_model = CostModel(**cfg.get("costs", {}))
    engine = BacktestEngine(
        pricer=BlackScholesPricer(),
        strategy=_build_strategy(cfg),
        cost_model=cost_model,
        initial_capital=float(cfg["initial_capital"]),
        risk_free_rate=float(cfg.get("risk_free_rate", 0.04)),
        vol_model=cfg.get("vol_model", "realized"),
        vol_window=int(cfg.get("vol_window", 20)),
        iv_constant=float(cfg.get("iv_constant", 0.20)),
    )

    print("Lancement du backtest...")
    result = engine.run(bars, cfg["symbol"])
    report = compute_performance(result.equity_curve, result.trades, result.initial_capital)

    print()
    print(format_report(report))

    out = Path(output_dir or "output")
    out.mkdir(parents=True, exist_ok=True)
    result.equity_curve.to_csv(out / "equity_curve.csv")
    if not result.trades.empty:
        result.trades.to_csv(out / "trades.csv", index=False)
    _save_equity_plot(result.equity_curve, out / "equity_curve.png")
    print(f"\nSorties écrites dans : {out.resolve()}/")


def _save_equity_plot(equity_curve, path) -> None:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return
    fig, ax = plt.subplots(figsize=(10, 5))
    equity_curve.plot(ax=ax)
    ax.set_title("Courbe d'equity du backtest")
    ax.set_xlabel("Date")
    ax.set_ylabel("Equity (USD)")
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=100)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(prog="bourse", description="Backtesting d'options")
    sub = parser.add_subparsers(dest="command", required=True)

    bt = sub.add_parser("backtest", help="Lancer un backtest depuis un fichier de config")
    bt.add_argument("--config", required=True, help="Chemin du fichier YAML de configuration")
    bt.add_argument("--output", default=None, help="Répertoire de sortie (défaut: ./output)")

    args = parser.parse_args()
    if args.command == "backtest":
        run_backtest(args.config, args.output)


if __name__ == "__main__":
    main()
