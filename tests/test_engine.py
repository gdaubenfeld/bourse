"""Test du moteur de backtest sur données synthétiques déterministes."""

import numpy as np
import pandas as pd

from bourse.backtest.costs import CONTRACT_MULTIPLIER, CostModel
from bourse.backtest.engine import BacktestEngine
from bourse.backtest.portfolio import Portfolio
from bourse.data.bs_pricer import BlackScholesPricer
from bourse.strategies.long_call import LongCallStrategy


def _uptrend_bars(n=120, start=100.0, daily=0.004):
    """Série de clôtures en tendance haussière régulière (jours ouvrés)."""
    dates = pd.date_range("2020-01-01", periods=n, freq="B")
    closes = start * (1 + daily) ** np.arange(n)
    return pd.DataFrame({"close": closes}, index=dates)


def test_open_position_debits_cash():
    portfolio = Portfolio(cash=10_000.0, cost_model=CostModel())
    expiry = pd.Timestamp("2020-03-01")
    portfolio.open_position(
        date=pd.Timestamp("2020-01-31"),
        symbol="SPY",
        strike=100.0,
        expiry=expiry,
        is_call=True,
        contracts=1,
        mid_price=5.0,
    )
    # Cash débité d'environ 5 * 100 + commission (+ slippage).
    assert portfolio.cash < 10_000.0
    assert 9_400.0 < portfolio.cash < 9_500.0
    assert len(portfolio.positions) == 1


def test_close_realizes_pnl_and_frees_position():
    portfolio = Portfolio(cash=10_000.0, cost_model=CostModel())
    pos = portfolio.open_position(
        date=pd.Timestamp("2020-01-31"),
        symbol="SPY",
        strike=100.0,
        expiry=pd.Timestamp("2020-03-01"),
        is_call=True,
        contracts=1,
        mid_price=5.0,
    )
    pos.mark_price = 8.0
    pnl = portfolio.close_position(
        pos, date=pd.Timestamp("2020-02-15"), mid_price=8.0, reason="take_profit"
    )
    assert pnl > 0  # sorti plus haut qu'entré
    assert portfolio.positions == []


def test_engine_runs_end_to_end():
    bars = _uptrend_bars()
    engine = BacktestEngine(
        pricer=BlackScholesPricer(),
        strategy=LongCallStrategy(
            dte=30, momentum_lookback=20, momentum_threshold=0.0, take_profit=0.5, exit_dte=5
        ),
        cost_model=CostModel(),
        initial_capital=10_000.0,
        vol_model="constant",
        iv_constant=0.20,
    )
    result = engine.run(bars, "SPY")

    # Une valeur d'equity par barre.
    assert len(result.equity_curve) == len(bars)
    # La tendance haussière doit déclencher au moins un aller-retour.
    assert not result.trades.empty
    actions = set(result.trades["action"])
    assert "OPEN" in actions
    assert "CLOSE" in actions
    # Pas de position résiduelle qui ferait diverger l'equity (toutes clôturées à terme).
    assert result.equity_curve.iloc[-1] > 0


def test_no_lookahead_history_bounded():
    """La stratégie ne doit voir que l'historique jusqu'à la barre courante."""
    seen_lengths = []
    bars = _uptrend_bars(n=30)

    class Spy(LongCallStrategy):
        def on_bar(self, *, date, spot, history, portfolio):
            seen_lengths.append(len(history))
            # Vérifie que la dernière date de l'historique == date courante.
            assert history.index[-1] == date
            return []

    engine = BacktestEngine(
        pricer=BlackScholesPricer(),
        strategy=Spy(),
        cost_model=CostModel(),
        initial_capital=10_000.0,
        vol_model="constant",
    )
    engine.run(bars, "SPY")
    # L'historique grandit de 1 à n.
    assert seen_lengths == list(range(1, len(bars) + 1))


def test_contract_multiplier_constant():
    assert CONTRACT_MULTIPLIER == 100
