"""Interfaces abstraites pour les sources de données et le pricing d'options.

Le moteur de backtest ne dépend QUE de ces interfaces. Cela permet de brancher
plus tard un vrai fournisseur d'options historiques (Polygon.io, ORATS, CBOE...)
en implémentant une nouvelle classe `OptionPricer`, sans toucher au moteur.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

import pandas as pd


class UnderlyingDataProvider(ABC):
    """Fournit l'historique de prix d'un sous-jacent (actions, indices, ETF)."""

    @abstractmethod
    def get_bars(
        self,
        symbol: str,
        start: str,
        end: str,
        bar_size: str = "1 day",
    ) -> pd.DataFrame:
        """Retourne un DataFrame indexé par date avec au minimum une colonne `close`.

        Colonnes attendues (quand disponibles) : open, high, low, close, volume.
        L'index doit être un `DatetimeIndex` trié par ordre croissant.
        """
        raise NotImplementedError


@dataclass(frozen=True)
class Greeks:
    """Sensibilités d'une option (par unité de sous-jacent, pas par contrat)."""

    delta: float
    gamma: float
    theta: float  # par an ; diviser par 365 pour un theta journalier
    vega: float


@dataclass(frozen=True)
class OptionQuote:
    """Prix théorique d'une option et ses greeks."""

    price: float
    greeks: Greeks


class OptionPricer(ABC):
    """Calcule le prix (et les greeks) d'une option européenne.

    Dans la v1, l'implémentation est synthétique (Black-Scholes). Une
    implémentation future pourra lire des chaînes d'options historiques réelles.
    """

    @abstractmethod
    def price(
        self,
        spot: float,
        strike: float,
        dte: float,
        iv: float,
        rate: float,
        is_call: bool = True,
        q: float = 0.0,
    ) -> OptionQuote:
        """Prix d'une option.

        Args:
            spot: prix du sous-jacent.
            strike: prix d'exercice.
            dte: jours jusqu'à l'échéance (days-to-expiration).
            iv: volatilité annualisée (implicite ou estimée).
            rate: taux sans risque annualisé.
            is_call: True pour un call, False pour un put.
            q: rendement de dividende continu annualisé du sous-jacent.
        """
        raise NotImplementedError
