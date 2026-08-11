"""Stratégie exemple : achat de calls sur signal de momentum.

Logique volontairement simple et lisible (c'est un point de départ, pas un
graal) :
  - À l'achat : si le rendement du sous-jacent sur `momentum_lookback` jours
    dépasse `momentum_threshold` et qu'aucune position n'est ouverte, on achète
    `contracts` call(s) d'échéance ~`dte` jours, strike = `moneyness` * spot.
  - À la sortie : take-profit à `take_profit` (+100% par défaut sur la prime),
    ou sortie forcée à `exit_dte` jours de l'échéance (on évite le theta final).
"""

from __future__ import annotations

import pandas as pd

from ..backtest.portfolio import OptionPosition, Portfolio
from .base import OpenSignal, Strategy


class LongCallStrategy(Strategy):
    def __init__(
        self,
        *,
        dte: int = 30,
        moneyness: float = 1.0,
        momentum_lookback: int = 20,
        momentum_threshold: float = 0.0,
        take_profit: float = 1.0,
        exit_dte: int = 5,
        contracts: int = 1,
    ):
        self.dte = dte
        self.moneyness = moneyness
        self.momentum_lookback = momentum_lookback
        self.momentum_threshold = momentum_threshold
        self.take_profit = take_profit
        self.exit_dte = exit_dte
        self.contracts = contracts

    def on_bar(
        self,
        *,
        date: pd.Timestamp,
        spot: float,
        history: pd.DataFrame,
        portfolio: Portfolio,
    ) -> list[OpenSignal]:
        # Une seule position ouverte à la fois (simplicité).
        if portfolio.positions:
            return []
        if len(history) <= self.momentum_lookback:
            return []

        past_close = history["close"].iloc[-self.momentum_lookback - 1]
        momentum = spot / past_close - 1.0
        if momentum <= self.momentum_threshold:
            return []

        strike = round(self.moneyness * spot, 0)  # strike arrondi (grille réelle)
        expiry = date + pd.Timedelta(days=self.dte)
        return [
            OpenSignal(strike=strike, expiry=expiry, is_call=True, contracts=self.contracts)
        ]

    def should_close(
        self,
        *,
        date: pd.Timestamp,
        spot: float,
        position: OptionPosition,
    ) -> tuple[bool, str]:
        days_left = (position.expiry - date).days
        if days_left <= self.exit_dte:
            return True, "exit_dte"

        # Take-profit sur la prime (mark vs prime d'entrée mid).
        if position.entry_price > 0:
            gain = position.mark_price / position.entry_price - 1.0
            if gain >= self.take_profit:
                return True, "take_profit"

        return False, ""
