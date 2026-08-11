"""Interface de stratégie (multi-jambes).

Une stratégie observe le marché à chaque barre (`on_bar`) et émet des
`TradeSignal` — chacun décrit un trade complet (une ou plusieurs jambes options
et/ou une jambe actions). La logique de sortie (`should_close`) s'applique au
niveau du trade entier. Le moteur reste agnostique de la stratégie concrète et
se charge de valoriser les jambes (via `VolModel` + `OptionPricer`).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

import pandas as pd

from ..backtest.costs import CONTRACT_MULTIPLIER
from ..backtest.portfolio import Portfolio, Trade


@dataclass(frozen=True)
class OptionLegSpec:
    is_call: bool
    strike: float
    expiry: pd.Timestamp
    contracts: int   # >0 long, <0 short


@dataclass(frozen=True)
class StockLegSpec:
    shares: int      # >0 long, <0 short


@dataclass(frozen=True)
class TradeSignal:
    """Un trade à ouvrir : jambes options et/ou actions."""

    option_legs: tuple[OptionLegSpec, ...] = ()
    stock_legs: tuple[StockLegSpec, ...] = field(default=())


class Strategy(ABC):
    """Classe de base des stratégies."""

    #: nom court affiché dans les rapports comparatifs.
    name: str = "strategy"

    @abstractmethod
    def on_bar(
        self,
        *,
        date: pd.Timestamp,
        spot: float,
        history: pd.DataFrame,
        portfolio: Portfolio,
    ) -> list[TradeSignal]:
        """Émet d'éventuels trades pour la barre courante.

        `history` contient les barres jusqu'à `date` incluse (pas de look-ahead).
        """
        raise NotImplementedError

    @abstractmethod
    def should_close(
        self,
        *,
        date: pd.Timestamp,
        spot: float,
        trade: Trade,
    ) -> tuple[bool, str]:
        """Décide si un trade ouvert doit être fermé. (True, raison) ou (False, "")."""
        raise NotImplementedError

    # --- Helpers communs -------------------------------------------------

    def _has_own_trade(self, portfolio: Portfolio) -> bool:
        """True si cette stratégie a déjà un trade ouvert (une position à la fois)."""
        return any(t.strategy == self.name for t in portfolio.trades)


def entry_basis(trade: Trade) -> float:
    """Base d'entrée (USD) : >0 pour un débit net (long), <0 pour un crédit net (short)."""
    basis = sum(
        leg.entry_fill * leg.contracts * CONTRACT_MULTIPLIER for leg in trade.option_legs
    )
    basis += sum(leg.entry_fill * leg.shares for leg in trade.stock_legs)
    return basis


def unrealized_pnl(trade: Trade) -> float:
    """P&L latent (USD) = valeur de marché courante − base d'entrée."""
    return trade.market_value() - entry_basis(trade)
