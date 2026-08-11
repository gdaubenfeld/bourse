"""Moteur de backtest événementiel pour stratégies d'options multi-jambes.

Boucle, barre par barre (pas de look-ahead) :
  1. mark-to-market des trades ouverts (options via VolModel + OptionPricer,
     actions au spot) ;
  2. gestion des échéances + décisions de sortie de la stratégie ;
  3. signaux d'ouverture -> valorisation des jambes -> nouveaux trades ;
  4. enregistrement de l'equity.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from ..data.base import OptionPricer
from ..data.vol_model import VolModel
from ..strategies.base import Strategy, TradeSignal
from .costs import CostModel
from .portfolio import OptionLegOrder, Portfolio, StockLegOrder, Trade


@dataclass
class BacktestResult:
    """Sortie d'un backtest : courbe d'equity + journal des trades."""

    equity_curve: pd.Series
    trades: pd.DataFrame
    initial_capital: float
    strategy_name: str = ""


class BacktestEngine:
    def __init__(
        self,
        *,
        pricer: OptionPricer,
        vol_model: VolModel,
        strategy: Strategy,
        cost_model: CostModel,
        initial_capital: float,
        risk_free_rate: float = 0.04,
        dividend_yield: float = 0.0,
    ):
        self.pricer = pricer
        self.vol_model = vol_model
        self.strategy = strategy
        self.cost_model = cost_model
        self.initial_capital = initial_capital
        self.rate = risk_free_rate
        self.q = dividend_yield

    def _price_option(
        self, spot: float, strike: float, dte: float, is_call: bool, history: pd.DataFrame
    ) -> float:
        iv = self.vol_model.iv(spot, strike, dte, history)
        return self.pricer.price(spot, strike, dte, iv, self.rate, is_call, self.q).price

    def _mark_trade(self, trade: Trade, date: pd.Timestamp, spot: float, history: pd.DataFrame):
        for leg in trade.option_legs:
            dte = (leg.expiry - date).days
            leg.mark_price = self._price_option(spot, leg.strike, dte, leg.is_call, history)
        for leg in trade.stock_legs:
            leg.mark_price = spot

    def _open_signal(
        self,
        signal: TradeSignal,
        date: pd.Timestamp,
        spot: float,
        symbol: str,
        history: pd.DataFrame,
    ) -> None:
        option_orders: list[OptionLegOrder] = []
        for leg in signal.option_legs:
            dte = (leg.expiry - date).days
            if dte <= 0:
                return  # échéance invalide : on ignore tout le signal
            mid = self._price_option(spot, leg.strike, dte, leg.is_call, history)
            option_orders.append(
                OptionLegOrder(
                    is_call=leg.is_call,
                    strike=leg.strike,
                    expiry=leg.expiry,
                    contracts=leg.contracts,
                    mid=mid,
                    spread_pct=self.cost_model.option_spread_pct(spot, leg.strike, dte),
                )
            )
        stock_orders = [StockLegOrder(shares=s.shares, price=spot) for s in signal.stock_legs]

        self.portfolio.open_trade(
            date=date,
            symbol=symbol,
            strategy=self.strategy.name,
            option_orders=option_orders,
            stock_orders=stock_orders,
        )

    def run(self, bars: pd.DataFrame, symbol: str) -> BacktestResult:
        self.portfolio = Portfolio(cash=self.initial_capital, cost_model=self.cost_model)
        equity_dates: list[pd.Timestamp] = []
        equity_values: list[float] = []

        for i, (date, row) in enumerate(bars.iterrows()):
            spot = float(row["close"])
            history = bars.iloc[: i + 1]

            # 1. Mark-to-market.
            for trade in self.portfolio.trades:
                self._mark_trade(trade, date, spot, history)

            # 2. Échéances + sorties (itération sur copie).
            for trade in list(self.portfolio.trades):
                exp = trade.primary_expiry()
                if exp is not None and date >= exp:
                    self.portfolio.close_trade(trade, date=date, reason="expired")
                    continue
                close, reason = self.strategy.should_close(date=date, spot=spot, trade=trade)
                if close:
                    self.portfolio.close_trade(trade, date=date, reason=reason)

            # 3. Signaux d'ouverture.
            for signal in self.strategy.on_bar(
                date=date, spot=spot, history=history, portfolio=self.portfolio
            ):
                self._open_signal(signal, date, spot, symbol, history)

            # 4. Equity.
            equity_dates.append(date)
            equity_values.append(self.portfolio.equity())

        equity_curve = pd.Series(
            equity_values, index=pd.DatetimeIndex(equity_dates), name="equity"
        )
        trades = pd.DataFrame(self.portfolio.trade_log)
        return BacktestResult(
            equity_curve=equity_curve,
            trades=trades,
            initial_capital=self.initial_capital,
            strategy_name=self.strategy.name,
        )
