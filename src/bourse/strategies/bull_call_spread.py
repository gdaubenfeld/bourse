"""Bull call spread (spread haussier à débit) sur signal de momentum.

Achat d'un call ~ATM + vente d'un call OTM de même échéance. Le call vendu
finance en partie l'achat : coût réduit, prime de risque de variance en partie
récupérée, mais gain plafonné. Risque défini (perte max = débit payé).
"""

from __future__ import annotations

from ..backtest.portfolio import Trade
from ..data.contracts import nearest_listed_expiry, snap_strike
from .base import OptionLegSpec, Portfolio, Strategy, TradeSignal, entry_basis, unrealized_pnl


class BullCallSpreadStrategy(Strategy):
    name = "bull_call_spread"

    def __init__(
        self,
        *,
        dte: int = 30,
        long_moneyness: float = 1.0,
        short_moneyness: float = 1.05,
        strike_increment: float = 1.0,
        expiry_cadence: str = "monthly",
        momentum_lookback: int = 20,
        momentum_threshold: float = 0.0,
        take_profit: float = 0.5,
        exit_dte: int = 5,
        contracts: int = 1,
    ):
        self.dte = dte
        self.long_moneyness = long_moneyness
        self.short_moneyness = short_moneyness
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

        expiry = nearest_listed_expiry(date, self.dte, self.expiry_cadence)
        long_k = snap_strike(self.long_moneyness * spot, self.strike_increment)
        short_k = snap_strike(self.short_moneyness * spot, self.strike_increment)
        if short_k <= long_k:
            short_k = long_k + self.strike_increment
        return [
            TradeSignal(
                option_legs=(
                    OptionLegSpec(True, long_k, expiry, self.contracts),
                    OptionLegSpec(True, short_k, expiry, -self.contracts),
                )
            )
        ]

    def should_close(self, *, date, spot, trade: Trade) -> tuple[bool, str]:
        exp = trade.primary_expiry()
        if exp is not None and (exp - date).days <= self.exit_dte:
            return True, "exit_dte"
        basis = entry_basis(trade)  # débit net > 0
        if basis > 0 and unrealized_pnl(trade) >= self.take_profit * basis:
            return True, "take_profit"
        return False, ""
