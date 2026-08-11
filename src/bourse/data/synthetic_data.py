"""Source de données synthétique (mouvement brownien géométrique).

Utile pour : développer/tester hors-ligne, sans IB Gateway ni accès réseau, et
de façon reproductible (graine fixe). À ne PAS confondre avec de vraies données
de marché — c'est un générateur, pas une source réelle.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .base import UnderlyingDataProvider


class SyntheticDataProvider(UnderlyingDataProvider):
    """Génère des clôtures journalières via un GBM paramétrable."""

    def __init__(self, s0: float = 100.0, mu: float = 0.08, sigma: float = 0.20, seed: int = 42):
        self.s0 = s0
        self.mu = mu       # drift annualisé
        self.sigma = sigma  # vol annualisée
        self.seed = seed

    def get_bars(
        self,
        symbol: str,
        start: str,
        end: str,
        bar_size: str = "1 day",
    ) -> pd.DataFrame:
        dates = pd.date_range(start, end, freq="B")  # jours ouvrés
        n = len(dates)
        if n == 0:
            raise ValueError(f"Plage de dates vide : {start}..{end}")

        rng = np.random.default_rng(self.seed)
        dt = 1.0 / 252.0
        shocks = rng.normal(
            (self.mu - 0.5 * self.sigma**2) * dt,
            self.sigma * np.sqrt(dt),
            size=n - 1,
        )
        log_path = np.concatenate([[0.0], np.cumsum(shocks)])
        closes = self.s0 * np.exp(log_path)

        df = pd.DataFrame({"close": closes}, index=dates)
        df.index.name = "date"
        return df
