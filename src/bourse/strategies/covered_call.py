"""Covered call : détention du sous-jacent + vente de calls OTM.

Long `100 * contracts` actions et vente d'un call OTM de même quantité. On
encaisse la prime (VRP) en échange d'un plafonnement du gain au-dessus du strike.
Modélisation v2 : le trade complet (actions + call) est fermé puis rouvert à
chaque cycle (roll simplifié) ; les coûts actions étant faibles, l'effet sur la
comparaison reste marginal.
"""

from __future__ import annotations

from ..backtest.costs import CONTRACT_MULTIPLIER
from ..backtest.portfolio import Trade
from ..data.contracts import nearest_listed_expiry, snap_strike
from .base import OptionLegSpec, Portfolio, StockLegSpec, Strategy, TradeSignal


class CoveredCallStrategy(Strategy):
    name = "covered_call"

    def __init__(
        self,
        *,
        dte: int = 30,
        call_moneyness: float = 1.05,
        strike_increment: float = 1.0,
        expiry_cadence: str = "monthly",
        exit_dte: int = 5,
        contracts: int = 1,
    ):
        self.dte = dte
        self.call_moneyness = call_moneyness
        self.strike_increment = strike_increment
        self.expiry_cadence = expiry_cadence
        self.exit_dte = exit_dte
        self.contracts = contracts

    def on_bar(self, *, date, spot, history, portfolio: Portfolio) -> list[TradeSignal]:
        if self._has_own_trade(portfolio):
            return []
        shares = self.contracts * CONTRACT_MULTIPLIER
        # On ne s'engage que si le cash couvre l'achat des actions.
        if portfolio.cash < shares * spot:
            return []
        strike = snap_strike(self.call_moneyness * spot, self.strike_increment)
        expiry = nearest_listed_expiry(date, self.dte, self.expiry_cadence)
        return [
            TradeSignal(
                option_legs=(OptionLegSpec(True, strike, expiry, -self.contracts),),
                stock_legs=(StockLegSpec(shares=shares),),
            )
        ]

    def should_close(self, *, date, spot, trade: Trade) -> tuple[bool, str]:
        exp = trade.primary_expiry()
        if exp is not None and (exp - date).days <= self.exit_dte:
            return True, "roll"
        return False, ""
