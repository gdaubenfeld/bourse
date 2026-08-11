"""Cash-secured put : vente systématique de puts OTM.

Vend un put OTM et immobilise le cash comme collatéral. Encaisse la prime de
risque de variance (on est vendeur de vol) au lieu de la payer. Récolte
régulière, mais risque de queue si le sous-jacent chute fortement (le put vendu
prend beaucoup de valeur). Entrée systématique dès qu'on est à plat (pas de
filtre directionnel) : c'est une stratégie de portage de prime.
"""

from __future__ import annotations

from ..backtest.portfolio import Trade
from ..data.contracts import nearest_listed_expiry, snap_strike
from .base import OptionLegSpec, Portfolio, Strategy, TradeSignal, entry_basis, unrealized_pnl


class CashSecuredPutStrategy(Strategy):
    name = "cash_secured_put"

    def __init__(
        self,
        *,
        dte: int = 30,
        moneyness: float = 0.95,
        strike_increment: float = 1.0,
        expiry_cadence: str = "monthly",
        profit_target: float = 0.5,   # racheter à 50 % de la prime encaissée
        exit_dte: int = 5,
        contracts: int = 1,
    ):
        self.dte = dte
        self.moneyness = moneyness
        self.strike_increment = strike_increment
        self.expiry_cadence = expiry_cadence
        self.profit_target = profit_target
        self.exit_dte = exit_dte
        self.contracts = contracts

    def on_bar(self, *, date, spot, history, portfolio: Portfolio) -> list[TradeSignal]:
        if self._has_own_trade(portfolio):
            return []
        strike = snap_strike(self.moneyness * spot, self.strike_increment)
        expiry = nearest_listed_expiry(date, self.dte, self.expiry_cadence)
        return [
            TradeSignal(
                option_legs=(OptionLegSpec(False, strike, expiry, -self.contracts),)
            )
        ]

    def should_close(self, *, date, spot, trade: Trade) -> tuple[bool, str]:
        exp = trade.primary_expiry()
        if exp is not None and (exp - date).days <= self.exit_dte:
            return True, "exit_dte"
        credit = -entry_basis(trade)  # base négative (crédit) -> credit > 0
        if credit > 0 and unrealized_pnl(trade) >= self.profit_target * credit:
            return True, "profit_target"
        return False, ""
