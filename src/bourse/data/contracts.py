"""Grille de contrats réaliste : strikes discrets et échéances réellement cotées.

Dans la réalité on ne peut pas acheter n'importe quel strike ni n'importe quelle
échéance : les strikes suivent un pas (ex. 1 $ pour SPY) et les échéances tombent
sur des dates listées (vendredis mensuels = 3e vendredi du mois, +/- hebdo).
Faire choisir aux stratégies des contrats hors grille surestime la précision.
"""

from __future__ import annotations

import pandas as pd


def snap_strike(target: float, increment: float = 1.0) -> float:
    """Arrondit un strike cible au pas de cotation le plus proche."""
    if increment <= 0:
        return round(target, 2)
    return round(round(target / increment) * increment, 2)


def _third_friday(year: int, month: int) -> pd.Timestamp:
    """3e vendredi du mois (échéance mensuelle standard des options US)."""
    first = pd.Timestamp(year=year, month=month, day=1)
    # weekday(): lundi=0 ... vendredi=4.
    offset = (4 - first.weekday()) % 7
    first_friday = first + pd.Timedelta(days=offset)
    return first_friday + pd.Timedelta(weeks=2)


def _monthly_expiries_around(date: pd.Timestamp, months: int = 4) -> list[pd.Timestamp]:
    """Liste des 3es vendredis depuis le mois courant sur `months` mois."""
    out = []
    y, m = date.year, date.month
    for _ in range(months + 1):
        out.append(_third_friday(y, m))
        m += 1
        if m > 12:
            m = 1
            y += 1
    return out


def nearest_listed_expiry(
    date: pd.Timestamp,
    target_dte: int,
    cadence: str = "monthly",
) -> pd.Timestamp:
    """Échéance cotée dont le DTE est le plus proche de `target_dte` (>= date).

    cadence : 'monthly' (3e vendredi) ou 'weekly' (tous les vendredis).
    """
    date = pd.Timestamp(date).normalize()
    target = date + pd.Timedelta(days=target_dte)

    if cadence == "weekly":
        # Vendredis dans une fenêtre autour de la cible.
        start = date + pd.Timedelta(days=1)
        end = target + pd.Timedelta(days=10)
        candidates = list(pd.date_range(start, end, freq="W-FRI"))
    elif cadence == "monthly":
        candidates = [e for e in _monthly_expiries_around(date, months=6) if e > date]
    else:
        raise ValueError(f"cadence inconnue : {cadence!r} (attendu 'monthly' ou 'weekly')")

    if not candidates:
        return target
    return min(candidates, key=lambda e: abs((e - target).days))
