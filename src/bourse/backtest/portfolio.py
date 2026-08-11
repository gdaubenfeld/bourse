"""Portefeuille multi-jambes : trades (groupes de jambes options + actions), cash,
valorisation mark-to-market.

Un `Trade` regroupe plusieurs jambes ouvertes/fermées atomiquement (ex. un bull
call spread = 2 jambes options ; un covered call = 1 jambe actions + 1 jambe
option). Cela permet des stratégies multi-jambes tout en gardant une
comptabilité cash cohérente.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from .costs import CONTRACT_MULTIPLIER, CostModel


@dataclass(frozen=True)
class OptionLegOrder:
    """Ordre d'ouverture d'une jambe option (prix fournis par le moteur)."""

    is_call: bool
    strike: float
    expiry: pd.Timestamp
    contracts: int   # >0 long, <0 short
    mid: float
    spread_pct: float


@dataclass(frozen=True)
class StockLegOrder:
    """Ordre d'ouverture d'une jambe actions."""

    shares: int      # >0 long, <0 short
    price: float


@dataclass
class OptionLeg:
    is_call: bool
    strike: float
    expiry: pd.Timestamp
    contracts: int
    entry_mid: float
    entry_fill: float
    mark_price: float = 0.0

    def market_value(self) -> float:
        return self.mark_price * self.contracts * CONTRACT_MULTIPLIER


@dataclass
class StockLeg:
    shares: int
    entry_price: float
    entry_fill: float
    mark_price: float = 0.0

    def market_value(self) -> float:
        return self.mark_price * self.shares


@dataclass
class Trade:
    trade_id: int
    symbol: str
    strategy: str
    entry_date: pd.Timestamp
    option_legs: list[OptionLeg] = field(default_factory=list)
    stock_legs: list[StockLeg] = field(default_factory=list)

    def market_value(self) -> float:
        return sum(leg.market_value() for leg in self.option_legs) + sum(
            leg.market_value() for leg in self.stock_legs
        )

    def primary_expiry(self) -> pd.Timestamp | None:
        """Échéance la plus proche parmi les jambes options (None si actions seules)."""
        if not self.option_legs:
            return None
        return min(leg.expiry for leg in self.option_legs)


@dataclass
class Portfolio:
    cash: float
    cost_model: CostModel
    trades: list[Trade] = field(default_factory=list)
    trade_log: list[dict] = field(default_factory=list)
    _next_id: int = 0

    def equity(self) -> float:
        """Capital total = cash + valeur de marché des trades ouverts."""
        return self.cash + sum(t.market_value() for t in self.trades)

    def open_trade(
        self,
        *,
        date: pd.Timestamp,
        symbol: str,
        strategy: str,
        option_orders: list[OptionLegOrder] | None = None,
        stock_orders: list[StockLegOrder] | None = None,
    ) -> Trade:
        option_orders = option_orders or []
        stock_orders = stock_orders or []
        self._next_id += 1
        trade = Trade(
            trade_id=self._next_id,
            symbol=symbol,
            strategy=strategy,
            entry_date=date,
        )

        for o in option_orders:
            fill = self.cost_model.fill_price(
                o.mid, is_buy=o.contracts > 0, spread_pct=o.spread_pct
            )
            commission = self.cost_model.commission(o.contracts)
            self.cash -= fill * o.contracts * CONTRACT_MULTIPLIER + commission
            trade.option_legs.append(
                OptionLeg(
                    is_call=o.is_call,
                    strike=o.strike,
                    expiry=o.expiry,
                    contracts=o.contracts,
                    entry_mid=o.mid,
                    entry_fill=fill,
                    mark_price=o.mid,
                )
            )

        for s in stock_orders:
            fill = self.cost_model.fill_price(
                s.price, is_buy=s.shares > 0, spread_pct=self.cost_model.stock_spread_pct
            )
            commission = self.cost_model.stock_commission(s.shares)
            self.cash -= fill * s.shares + commission
            trade.stock_legs.append(
                StockLeg(
                    shares=s.shares,
                    entry_price=s.price,
                    entry_fill=fill,
                    mark_price=s.price,
                )
            )

        self.trades.append(trade)
        self.trade_log.append(
            {
                "date": date,
                "trade_id": trade.trade_id,
                "strategy": strategy,
                "action": "OPEN",
                "legs": self._describe_legs(trade),
                "cash_after": self.cash,
            }
        )
        return trade

    def close_trade(self, trade: Trade, *, date: pd.Timestamp, reason: str = "") -> float:
        """Ferme toutes les jambes d'un trade. Retourne le P&L réalisé (USD)."""
        pnl = 0.0

        for leg in trade.option_legs:
            dte = max((leg.expiry - date).days, 0)
            spread_pct = self.cost_model.option_spread_pct(
                spot=leg.strike, strike=leg.strike, dte=dte  # spot≈strike : proxy neutre
            )
            fill = self.cost_model.fill_price(
                leg.mark_price, is_buy=leg.contracts < 0, spread_pct=spread_pct
            )
            commission = self.cost_model.commission(leg.contracts)
            proceeds = fill * leg.contracts * CONTRACT_MULTIPLIER - commission
            self.cash += proceeds
            pnl += proceeds - leg.entry_fill * leg.contracts * CONTRACT_MULTIPLIER

        for leg in trade.stock_legs:
            fill = self.cost_model.fill_price(
                leg.mark_price, is_buy=leg.shares < 0, spread_pct=self.cost_model.stock_spread_pct
            )
            commission = self.cost_model.stock_commission(leg.shares)
            proceeds = fill * leg.shares - commission
            self.cash += proceeds
            pnl += proceeds - leg.entry_fill * leg.shares

        self.trades.remove(trade)
        self.trade_log.append(
            {
                "date": date,
                "trade_id": trade.trade_id,
                "strategy": trade.strategy,
                "action": "CLOSE",
                "reason": reason,
                "legs": self._describe_legs(trade),
                "pnl": pnl,
                "cash_after": self.cash,
            }
        )
        return pnl

    @staticmethod
    def _describe_legs(trade: Trade) -> str:
        parts = []
        for leg in trade.option_legs:
            kind = "C" if leg.is_call else "P"
            parts.append(f"{leg.contracts:+d}x{kind}{leg.strike:g}@{leg.expiry.date()}")
        for leg in trade.stock_legs:
            parts.append(f"{leg.shares:+d}sh")
        return " ".join(parts)
