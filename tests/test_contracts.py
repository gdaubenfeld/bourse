"""Tests de la grille de contrats (strikes, échéances)."""

import pandas as pd

from bourse.data.contracts import nearest_listed_expiry, snap_strike


def test_snap_strike_rounds_to_increment():
    assert snap_strike(103.7, 1.0) == 104.0
    assert snap_strike(102.4, 5.0) == 100.0
    assert snap_strike(102.6, 5.0) == 105.0


def test_monthly_expiry_is_a_friday():
    date = pd.Timestamp("2024-01-03")
    exp = nearest_listed_expiry(date, target_dte=30, cadence="monthly")
    assert exp.weekday() == 4  # vendredi
    assert exp > date
    # 3e vendredi -> jour entre 15 et 21.
    assert 15 <= exp.day <= 21


def test_expiry_close_to_target_dte():
    date = pd.Timestamp("2024-06-03")
    exp = nearest_listed_expiry(date, target_dte=30, cadence="monthly")
    dte = (exp - date).days
    assert 15 <= dte <= 45  # échéance mensuelle la plus proche de 30j


def test_weekly_cadence_returns_friday():
    date = pd.Timestamp("2024-06-03")
    exp = nearest_listed_expiry(date, target_dte=14, cadence="weekly")
    assert exp.weekday() == 4
    assert 7 <= (exp - date).days <= 21
