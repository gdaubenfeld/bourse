"""Portefeuille : positions d'options, cash, valorisation mark-to-market."""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from .costs import CONTRACT_MULTIPLIER, CostModel


@dataclass
class OptionPosition:
    """Une position ouverte sur un call/put."""

    symbol: str
    strike: float
    expiry: pd.Timestamp
    is_call: bool
    contracts: int          # >0 long, <0 short
    entry_price: float      # prime par titre (mid) au moment de l'entrée
    entry_date: pd.Timestamp
    entry_fill: float       # prime effectivement payée (avec slippage)
    mark_price: float = 0.0  # dernière valorisation par titre

    def market_value(self) -> float:
        """Valeur de marché de la position (USD)."""
        return self.mark_price * self.contracts * CONTRACT_MULTIPLIER


@dataclass
class Portfolio:
    """État du portefeuille au fil du backtest."""

    cash: float
    cost_model: CostModel
    positions: list[OptionPosition] = field(default_factory=list)
    # Journal des transactions (utile pour l'analyse post-backtest).
    trades: list[dict] = field(default_factory=list)

    def equity(self) -> float:
        """Capital total = cash + valeur de marché des positions ouvertes."""
        return self.cash + sum(p.market_value() for p in self.positions)

    def open_position(
        self,
        *,
        date: pd.Timestamp,
        symbol: str,
        strike: float,
        expiry: pd.Timestamp,
        is_call: bool,
        contracts: int,
        mid_price: float,
    ) -> OptionPosition:
        """Ouvre une position, débite le cash (prime + commission + slippage)."""
        fill = self.cost_model.fill_price(mid_price, is_buy=contracts > 0)
        commission = self.cost_model.commission(contracts)
        cost = fill * contracts * CONTRACT_MULTIPLIER + commission
        self.cash -= cost

        pos = OptionPosition(
            symbol=symbol,
            strike=strike,
            expiry=expiry,
            is_call=is_call,
            contracts=contracts,
            entry_price=mid_price,
            entry_date=date,
            entry_fill=fill,
            mark_price=mid_price,
        )
        self.positions.append(pos)
        self.trades.append(
            {
                "date": date,
                "action": "OPEN",
                "strike": strike,
                "expiry": expiry,
                "contracts": contracts,
                "mid": mid_price,
                "fill": fill,
                "commission": commission,
                "cash_after": self.cash,
            }
        )
        return pos

    def close_position(
        self,
        pos: OptionPosition,
        *,
        date: pd.Timestamp,
        mid_price: float,
        reason: str = "",
    ) -> float:
        """Ferme une position, crédite le cash. Retourne le P&L réalisé (USD)."""
        # Fermer = transaction de sens opposé à la position.
        fill = self.cost_model.fill_price(mid_price, is_buy=pos.contracts < 0)
        commission = self.cost_model.commission(pos.contracts)
        proceeds = fill * pos.contracts * CONTRACT_MULTIPLIER - commission
        self.cash += proceeds

        entry_cost = pos.entry_fill * pos.contracts * CONTRACT_MULTIPLIER
        pnl = proceeds - entry_cost

        self.positions.remove(pos)
        self.trades.append(
            {
                "date": date,
                "action": "CLOSE",
                "reason": reason,
                "strike": pos.strike,
                "expiry": pos.expiry,
                "contracts": pos.contracts,
                "mid": mid_price,
                "fill": fill,
                "commission": commission,
                "pnl": pnl,
                "cash_after": self.cash,
            }
        )
        return pnl
