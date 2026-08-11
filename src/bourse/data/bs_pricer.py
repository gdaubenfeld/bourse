"""Pricing synthétique d'options par le modèle de Black-Scholes.

Approximation assumée de la v1 : on ne dispose pas de chaînes d'options
historiques réelles, donc on calcule le prix d'un call/put à partir de
l'historique du sous-jacent et d'une estimation de volatilité. Le prix
théorique diffère du marché réel (skew, vol implicite, dividendes ignorés),
mais cela suffit à valider la *mécanique* d'une stratégie.
"""

from __future__ import annotations

import math

from scipy.stats import norm

from .base import Greeks, OptionPricer, OptionQuote

# Un an calendaire, pour convertir les jours (dte) en fraction d'année.
_DAYS_PER_YEAR = 365.0


def _d1_d2(spot: float, strike: float, t: float, iv: float, rate: float) -> tuple[float, float]:
    """Termes d1 et d2 de Black-Scholes. `t` est en années, > 0."""
    vol_sqrt_t = iv * math.sqrt(t)
    d1 = (math.log(spot / strike) + (rate + 0.5 * iv * iv) * t) / vol_sqrt_t
    d2 = d1 - vol_sqrt_t
    return d1, d2


class BlackScholesPricer(OptionPricer):
    """Pricing closed-form Black-Scholes (options européennes, sans dividende)."""

    def price(
        self,
        spot: float,
        strike: float,
        dte: float,
        iv: float,
        rate: float,
        is_call: bool = True,
    ) -> OptionQuote:
        t = max(dte, 0.0) / _DAYS_PER_YEAR

        # Cas dégénérés : à l'échéance ou vol nulle -> valeur intrinsèque.
        if t <= 0.0 or iv <= 0.0:
            intrinsic = max(spot - strike, 0.0) if is_call else max(strike - spot, 0.0)
            delta = 0.0
            if intrinsic > 0.0:
                delta = 1.0 if is_call else -1.0
            return OptionQuote(
                price=intrinsic,
                greeks=Greeks(delta=delta, gamma=0.0, theta=0.0, vega=0.0),
            )

        d1, d2 = _d1_d2(spot, strike, t, iv, rate)
        discount = math.exp(-rate * t)
        pdf_d1 = norm.pdf(d1)

        if is_call:
            price = spot * norm.cdf(d1) - strike * discount * norm.cdf(d2)
            delta = norm.cdf(d1)
            theta = (
                -(spot * pdf_d1 * iv) / (2 * math.sqrt(t))
                - rate * strike * discount * norm.cdf(d2)
            )
        else:
            price = strike * discount * norm.cdf(-d2) - spot * norm.cdf(-d1)
            delta = norm.cdf(d1) - 1.0
            theta = (
                -(spot * pdf_d1 * iv) / (2 * math.sqrt(t))
                + rate * strike * discount * norm.cdf(-d2)
            )

        gamma = pdf_d1 / (spot * iv * math.sqrt(t))
        vega = spot * pdf_d1 * math.sqrt(t)

        return OptionQuote(
            price=price,
            greeks=Greeks(delta=delta, gamma=gamma, theta=theta, vega=vega),
        )
