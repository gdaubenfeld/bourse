"""Modèles de volatilité : produisent l'IV utilisée pour valoriser une option.

Point clé de la v2 : la vol *réalisée* du sous-jacent n'est PAS la vol
*implicite* à laquelle s'échangent les options. En moyenne, l'implicite est
plus élevée (prime de risque de variance, VRP) et varie avec le strike (skew).
Ignorer cela rend l'achat de calls trompeusement bon marché dans un backtest.

`VRPVolModel` corrige les deux biais :
    iv(K) = vol_réalisée + vrp_points + skew_slope * ln(K / S)

- `vrp_points` > 0 : on paie l'implicite au-dessus du réalisé (les acheteurs de
  prime surpaient, les vendeurs encaissent). ~0.03-0.04 en ordre de grandeur.
- `skew_slope` < 0 : les puts OTM (K < S) ont une IV plus élevée que les calls
  OTM (skew actions classique).
"""

from __future__ import annotations

import math
from abc import ABC, abstractmethod

import numpy as np
import pandas as pd

_TRADING_DAYS = 252


def realized_vol(history: pd.DataFrame, window: int) -> float:
    """Volatilité réalisée annualisée sur les `window` derniers rendements log."""
    closes = history["close"].to_numpy(dtype=float)
    if len(closes) < window + 1:
        window = len(closes) - 1
    if window < 2:
        return 0.20  # défaut prudent si historique trop court
    rets = np.diff(np.log(closes[-window - 1:]))
    return float(np.std(rets, ddof=1) * np.sqrt(_TRADING_DAYS))


class VolModel(ABC):
    """Fournit l'IV annualisée pour une option (strike, dte) donnée."""

    @abstractmethod
    def iv(self, spot: float, strike: float, dte: float, history: pd.DataFrame) -> float:
        raise NotImplementedError


class RealizedVolModel(VolModel):
    """IV = vol réalisée du sous-jacent (comportement v1, sans VRP ni skew)."""

    def __init__(self, window: int = 20, floor: float = 0.05):
        self.window = window
        self.floor = floor

    def iv(self, spot: float, strike: float, dte: float, history: pd.DataFrame) -> float:
        return max(realized_vol(history, self.window), self.floor)


class VRPVolModel(VolModel):
    """IV = vol réalisée + prime de risque de variance + skew (linéaire en log-moneyness)."""

    def __init__(
        self,
        window: int = 20,
        vrp_points: float = 0.03,
        skew_slope: float = -0.15,
        floor: float = 0.05,
    ):
        self.window = window
        self.vrp_points = vrp_points
        self.skew_slope = skew_slope
        self.floor = floor

    def iv(self, spot: float, strike: float, dte: float, history: pd.DataFrame) -> float:
        base = realized_vol(history, self.window) + self.vrp_points
        log_moneyness = math.log(strike / spot) if spot > 0 and strike > 0 else 0.0
        iv = base + self.skew_slope * log_moneyness
        return max(iv, self.floor)


def build_vol_model(cfg: dict) -> VolModel:
    """Construit un VolModel depuis la config (`vol_model` = 'realized' | 'vrp')."""
    name = cfg.get("vol_model", "vrp")
    window = int(cfg.get("vol_window", 20))
    if name == "realized":
        return RealizedVolModel(window=window)
    if name == "vrp":
        vrp = cfg.get("vrp", {})
        return VRPVolModel(
            window=window,
            vrp_points=float(vrp.get("vrp_points", 0.03)),
            skew_slope=float(vrp.get("skew_slope", -0.15)),
        )
    raise ValueError(f"vol_model inconnu : {name!r} (attendu 'realized' ou 'vrp')")
