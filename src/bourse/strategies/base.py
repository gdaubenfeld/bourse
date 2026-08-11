"""Interface de stratégie.

Une stratégie observe le marché à chaque pas de temps (`on_bar`) et émet des
signaux d'ouverture. La logique de sortie (take-profit, sortie forcée avant
échéance) est également portée par la stratégie via `should_close`. Le moteur
reste agnostique de la stratégie concrète.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

import pandas as pd

from ..backtest.portfolio import OptionPosition, Portfolio


@dataclass(frozen=True)
class OpenSignal:
    """Ordre d'ouverture émis par une stratégie."""

    strike: float
    expiry: pd.Timestamp
    is_call: bool
    contracts: int


class Strategy(ABC):
    """Classe de base des stratégies."""

    @abstractmethod
    def on_bar(
        self,
        *,
        date: pd.Timestamp,
        spot: float,
        history: pd.DataFrame,
        portfolio: Portfolio,
    ) -> list[OpenSignal]:
        """Émet d'éventuels signaux d'ouverture pour la barre courante.

        `history` contient les barres jusqu'à `date` incluse (pas de look-ahead).
        """
        raise NotImplementedError

    @abstractmethod
    def should_close(
        self,
        *,
        date: pd.Timestamp,
        spot: float,
        position: OptionPosition,
    ) -> tuple[bool, str]:
        """Décide si une position ouverte doit être fermée.

        Retourne (True, raison) pour fermer, (False, "") sinon.
        """
        raise NotImplementedError
