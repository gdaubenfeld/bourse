"""Registre nom -> classe de stratégie (utilisé par le CLI et la comparaison)."""

from __future__ import annotations

from .base import Strategy
from .bull_call_spread import BullCallSpreadStrategy
from .buy_and_hold import BuyAndHoldStrategy
from .cash_secured_put import CashSecuredPutStrategy
from .covered_call import CoveredCallStrategy
from .long_call import LongCallStrategy

STRATEGIES: dict[str, type[Strategy]] = {
    LongCallStrategy.name: LongCallStrategy,
    BullCallSpreadStrategy.name: BullCallSpreadStrategy,
    CashSecuredPutStrategy.name: CashSecuredPutStrategy,
    CoveredCallStrategy.name: CoveredCallStrategy,
    BuyAndHoldStrategy.name: BuyAndHoldStrategy,
}


def build_strategy(name: str, params: dict | None = None) -> Strategy:
    if name not in STRATEGIES:
        raise ValueError(f"Stratégie inconnue : {name!r}. Connues : {list(STRATEGIES)}")
    return STRATEGIES[name](**(params or {}))
