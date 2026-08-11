"""Buy-and-hold du sous-jacent : le benchmark de référence.

Achète le maximum d'actions au premier jour et conserve jusqu'au bout. C'est
l'étalon à battre : une stratégie d'options qui ne fait pas mieux que détenir
simplement SPY n'a pas de raison d'être.
"""

from __future__ import annotations

from ..backtest.portfolio import Trade
from .base import Portfolio, StockLegSpec, Strategy, TradeSignal


class BuyAndHoldStrategy(Strategy):
    name = "buy_and_hold"

    def __init__(self, *, cash_buffer: float = 0.99):
        # Fraction du cash investie (marge pour les frais).
        self.cash_buffer = cash_buffer

    def on_bar(self, *, date, spot, history, portfolio: Portfolio) -> list[TradeSignal]:
        if self._has_own_trade(portfolio):
            return []
        shares = int(portfolio.cash * self.cash_buffer / spot)
        if shares <= 0:
            return []
        return [TradeSignal(stock_legs=(StockLegSpec(shares=shares),))]

    def should_close(self, *, date, spot, trade: Trade) -> tuple[bool, str]:
        return False, ""  # jamais fermé
