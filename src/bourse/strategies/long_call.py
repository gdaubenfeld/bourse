"""Achat de calls nus sur signal de momentum.

Combat trois vents contraires (theta + prime de risque de variance + besoin
d'avoir raison sur direction ET timing). Sert de cas témoin dans le comparatif :
on s'attend à ce qu'il sous-performe le buy-and-hold.
"""

from __future__ import annotations

from ..backtest.portfolio import Trade
from ..data.contracts import nearest_listed_expiry, snap_strike
from .base import OptionLegSpec, Portfolio, Strategy, TradeSignal, unrealized_pnl


class LongCallStrategy(Strategy):
    name = "long_call"

    def __init__(
        self,
        *,
        dte: int = 30,
        moneyness: float = 1.0,
        strike_increment: float = 1.0,
        expiry_cadence: str = "monthly",
        momentum_lookback: int = 20,
        momentum_threshold: float = 0.0,
        take_profit: float = 1.0,
        exit_dte: int = 5,
        contracts: int = 1,
    ):
        self.dte = dte
        self.moneyness = moneyness
        self.strike_increment = strike_increment
        self.expiry_cadence = expiry_cadence
        self.momentum_lookback = momentum_lookback
        self.momentum_threshold = momentum_threshold
        self.take_profit = take_profit
        self.exit_dte = exit_dte
        self.contracts = contracts

    def on_bar(self, *, date, spot, history, portfolio: Portfolio) -> list[TradeSignal]:
        if self._has_own_trade(portfolio) or len(history) <= self.momentum_lookback:
            return []
        past = history["close"].iloc[-self.momentum_lookback - 1]
        if spot / past - 1.0 <= self.momentum_threshold:
            return []

        strike = snap_strike(self.moneyness * spot, self.strike_increment)
        expiry = nearest_listed_expiry(date, self.dte, self.expiry_cadence)
        return [
            TradeSignal(
                option_legs=(
                    OptionLegSpec(
                        is_call=True, strike=strike, expiry=expiry, contracts=self.contracts
                    ),
                )
            )
        ]

    def should_close(self, *, date, spot, trade: Trade) -> tuple[bool, str]:
        exp = trade.primary_expiry()
        if exp is not None and (exp - date).days <= self.exit_dte:
            return True, "exit_dte"
        basis = trade.option_legs[0].entry_fill * trade.option_legs[0].contracts * 100
        if basis > 0 and unrealized_pnl(trade) >= self.take_profit * basis:
            return True, "take_profit"
        return False, ""
