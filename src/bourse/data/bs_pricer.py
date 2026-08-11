"""Pricing synthétique d'options par le modèle de Black-Scholes-Merton.

Approximation assumée : faute de chaînes d'options historiques réelles, on
calcule le prix d'un call/put à partir de l'historique du sous-jacent et d'une
estimation de volatilité (fournie par un `VolModel`, cf. `vol_model.py`). Le
modèle intègre un rendement de dividende continu `q` (Black-Scholes-Merton),
important pour un ETF comme SPY (~1,3 %).

Le prix théorique diffère du marché réel (surface de vol réelle, exercice
américain ignoré, etc.), mais couplé à un modèle de vol avec prime de risque
de variance il suffit à *comparer* des stratégies entre elles.
"""

from __future__ import annotations

import math

from scipy.stats import norm

from .base import Greeks, OptionPricer, OptionQuote

_DAYS_PER_YEAR = 365.0


def _d1_d2(
    spot: float, strike: float, t: float, iv: float, rate: float, q: float
) -> tuple[float, float]:
    """Termes d1 et d2 de Black-Scholes-Merton. `t` en années, > 0."""
    vol_sqrt_t = iv * math.sqrt(t)
    d1 = (math.log(spot / strike) + (rate - q + 0.5 * iv * iv) * t) / vol_sqrt_t
    d2 = d1 - vol_sqrt_t
    return d1, d2


class BlackScholesPricer(OptionPricer):
    """Pricing closed-form Black-Scholes-Merton (options européennes, dividende continu)."""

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

        d1, d2 = _d1_d2(spot, strike, t, iv, rate, q)
        disc_r = math.exp(-rate * t)
        disc_q = math.exp(-q * t)
        pdf_d1 = norm.pdf(d1)

        if is_call:
            price = spot * disc_q * norm.cdf(d1) - strike * disc_r * norm.cdf(d2)
            delta = disc_q * norm.cdf(d1)
            theta = (
                -(spot * disc_q * pdf_d1 * iv) / (2 * math.sqrt(t))
                - rate * strike * disc_r * norm.cdf(d2)
                + q * spot * disc_q * norm.cdf(d1)
            )
        else:
            price = strike * disc_r * norm.cdf(-d2) - spot * disc_q * norm.cdf(-d1)
            delta = -disc_q * norm.cdf(-d1)
            theta = (
                -(spot * disc_q * pdf_d1 * iv) / (2 * math.sqrt(t))
                + rate * strike * disc_r * norm.cdf(-d2)
                - q * spot * disc_q * norm.cdf(-d1)
            )

        gamma = disc_q * pdf_d1 / (spot * iv * math.sqrt(t))
        vega = spot * disc_q * pdf_d1 * math.sqrt(t)

        return OptionQuote(
            price=price,
            greeks=Greeks(delta=delta, gamma=gamma, theta=theta, vega=vega),
        )
