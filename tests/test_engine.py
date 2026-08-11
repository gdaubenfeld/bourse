"""Tests du moteur de backtest multi-jambes sur données synthétiques."""

import numpy as np
import pandas as pd

from bourse.backtest.comparison import run_comparison
from bourse.backtest.costs import CostModel
from bourse.backtest.engine import BacktestEngine
from bourse.backtest.portfolio import OptionLegOrder, Portfolio, StockLegOrder
from bourse.data.bs_pricer import BlackScholesPricer
from bourse.data.vol_model import VolModel
from bourse.strategies.long_call import LongCallStrategy


class ConstVol(VolModel):
    def __init__(self, v: float = 0.20):
        self.v = v

    def iv(self, spot, strike, dte, history) -> float:
        return self.v


def _uptrend_bars(n=180, start=100.0, daily=0.003):
    dates = pd.date_range("2020-01-01", periods=n, freq="B")
    closes = start * (1 + daily) ** np.arange(n)
    return pd.DataFrame({"close": closes}, index=dates)


def test_open_trade_debits_cash():
    pf = Portfolio(cash=10_000.0, cost_model=CostModel())
    pf.open_trade(
        date=pd.Timestamp("2020-01-31"),
        symbol="SPY",
        strategy="t",
        option_orders=[
            OptionLegOrder(True, 100.0, pd.Timestamp("2020-03-20"), 1, mid=5.0, spread_pct=0.04)
        ],
    )
    assert 9_400.0 < pf.cash < 9_500.0
    assert len(pf.trades) == 1


def test_close_trade_realizes_pnl():
    pf = Portfolio(cash=10_000.0, cost_model=CostModel())
    trade = pf.open_trade(
        date=pd.Timestamp("2020-01-31"),
        symbol="SPY",
        strategy="t",
        option_orders=[
            OptionLegOrder(True, 100.0, pd.Timestamp("2020-03-20"), 1, mid=5.0, spread_pct=0.04)
        ],
    )
    trade.option_legs[0].mark_price = 9.0
    pnl = pf.close_trade(trade, date=pd.Timestamp("2020-02-15"), reason="tp")
    assert pnl > 0
    assert pf.trades == []


def test_spread_pnl_is_bounded():
    # Un bull call spread a un gain plafonné = (écart des strikes)*100 - débit.
    pf = Portfolio(cash=10_000.0, cost_model=CostModel())
    expiry = pd.Timestamp("2020-03-20")
    trade = pf.open_trade(
        date=pd.Timestamp("2020-01-31"),
        symbol="SPY",
        strategy="bcs",
        option_orders=[
            OptionLegOrder(True, 100.0, expiry, 1, mid=6.0, spread_pct=0.04),
            OptionLegOrder(True, 105.0, expiry, -1, mid=3.0, spread_pct=0.04),
        ],
    )
    # Très ITM à l'échéance : jambe longue ~ spot-K, jambe courte ~ -(spot-K).
    trade.option_legs[0].mark_price = 20.0   # 120 - 100
    trade.option_legs[1].mark_price = 15.0   # 120 - 105
    mv = trade.market_value()
    assert abs(mv - 500.0) < 1e-6  # (20-15)*100


def test_engine_runs_end_to_end():
    bars = _uptrend_bars()
    engine = BacktestEngine(
        pricer=BlackScholesPricer(),
        vol_model=ConstVol(0.20),
        strategy=LongCallStrategy(dte=30, take_profit=0.5, exit_dte=5),
        cost_model=CostModel(),
        initial_capital=10_000.0,
    )
    result = engine.run(bars, "SPY")
    assert len(result.equity_curve) == len(bars)
    assert not result.trades.empty
    assert "OPEN" in set(result.trades["action"])
    assert result.equity_curve.iloc[-1] > 0


def test_buy_and_hold_tracks_underlying():
    bars = _uptrend_bars(n=100)
    output = run_comparison(
        bars=bars,
        symbol="SPY",
        strategy_specs=[{"name": "buy_and_hold", "params": {}}],
        pricer=BlackScholesPricer(),
        vol_model=ConstVol(0.20),
        cost_model=CostModel(),
        initial_capital=10_000.0,
    )
    # Le rendement du B&H doit être proche du rendement du sous-jacent.
    underlying_ret = bars["close"].iloc[-1] / bars["close"].iloc[0] - 1.0
    bh_ret = output.benchmark_return
    assert abs(bh_ret - underlying_ret) < 0.02


def test_comparison_includes_benchmark_and_ranks():
    bars = _uptrend_bars(n=150)
    output = run_comparison(
        bars=bars,
        symbol="SPY",
        strategy_specs=[{"name": "long_call", "params": {"dte": 30}}],
        pricer=BlackScholesPricer(),
        vol_model=ConstVol(0.20),
        cost_model=CostModel(),
        initial_capital=10_000.0,
    )
    assert "buy_and_hold" in output.summary.index
    assert "long_call" in output.summary.index
    assert "excess_vs_benchmark" in output.summary.columns


def test_no_lookahead():
    bars = _uptrend_bars(n=40)
    seen = []

    class SpyStrat(LongCallStrategy):
        def on_bar(self, *, date, spot, history, portfolio):
            seen.append(len(history))
            assert history.index[-1] == date
            return []

    engine = BacktestEngine(
        pricer=BlackScholesPricer(),
        vol_model=ConstVol(),
        strategy=SpyStrat(),
        cost_model=CostModel(),
        initial_capital=10_000.0,
    )
    engine.run(bars, "SPY")
    assert seen == list(range(1, len(bars) + 1))


def test_stock_leg_marks_at_spot():
    pf = Portfolio(cash=10_000.0, cost_model=CostModel())
    trade = pf.open_trade(
        date=pd.Timestamp("2020-01-02"),
        symbol="SPY",
        strategy="bh",
        stock_orders=[StockLegOrder(shares=50, price=100.0)],
    )
    trade.stock_legs[0].mark_price = 110.0
    assert abs(trade.market_value() - 5_500.0) < 1e-6
