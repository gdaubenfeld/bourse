"""Moteur de backtest événementiel pour stratégies d'options.

Boucle, barre par barre (pas de look-ahead) :
  1. estimation de la volatilité (réalisée glissante ou constante) ;
  2. mark-to-market des positions ouvertes via l'`OptionPricer` ;
  3. gestion des échéances + décisions de sortie de la stratégie ;
  4. signaux d'ouverture de la stratégie -> nouvelles positions ;
  5. enregistrement de l'equity.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..data.base import OptionPricer
from ..strategies.base import Strategy
from .costs import CostModel
from .portfolio import Portfolio

_TRADING_DAYS = 252


@dataclass
class BacktestResult:
    """Sortie d'un backtest : courbe d'equity + journal des trades."""

    equity_curve: pd.Series      # indexée par date
    trades: pd.DataFrame
    initial_capital: float


def _realized_vol(history: pd.DataFrame, window: int) -> float:
    """Volatilité réalisée annualisée sur les `window` derniers rendements log."""
    closes = history["close"].to_numpy(dtype=float)
    if len(closes) < window + 1:
        window = len(closes) - 1
    rets = np.diff(np.log(closes[-window - 1:]))
    if len(rets) < 2:
        return 0.20  # défaut prudent si historique trop court
    return float(np.std(rets, ddof=1) * np.sqrt(_TRADING_DAYS))


class BacktestEngine:
    def __init__(
        self,
        *,
        pricer: OptionPricer,
        strategy: Strategy,
        cost_model: CostModel,
        initial_capital: float,
        risk_free_rate: float = 0.04,
        vol_model: str = "realized",
        vol_window: int = 20,
        iv_constant: float = 0.20,
    ):
        self.pricer = pricer
        self.strategy = strategy
        self.cost_model = cost_model
        self.initial_capital = initial_capital
        self.rate = risk_free_rate
        self.vol_model = vol_model
        self.vol_window = vol_window
        self.iv_constant = iv_constant

    def _iv(self, history: pd.DataFrame) -> float:
        if self.vol_model == "constant":
            return self.iv_constant
        if self.vol_model == "realized":
            return _realized_vol(history, self.vol_window)
        raise ValueError(f"vol_model inconnu : {self.vol_model!r}")

    def run(self, bars: pd.DataFrame, symbol: str) -> BacktestResult:
        portfolio = Portfolio(cash=self.initial_capital, cost_model=self.cost_model)
        equity_dates: list[pd.Timestamp] = []
        equity_values: list[float] = []

        for i, (date, row) in enumerate(bars.iterrows()):
            spot = float(row["close"])
            history = bars.iloc[: i + 1]
            iv = self._iv(history)

            # 1. Mark-to-market des positions ouvertes.
            for pos in portfolio.positions:
                dte = (pos.expiry - date).days
                quote = self.pricer.price(
                    spot=spot,
                    strike=pos.strike,
                    dte=dte,
                    iv=iv,
                    rate=self.rate,
                    is_call=pos.is_call,
                )
                pos.mark_price = quote.price

            # 2. Échéances + sorties (itération sur copie : on modifie la liste).
            for pos in list(portfolio.positions):
                dte = (pos.expiry - date).days
                if dte <= 0:
                    portfolio.close_position(
                        pos, date=date, mid_price=pos.mark_price, reason="expired"
                    )
                    continue
                close, reason = self.strategy.should_close(date=date, spot=spot, position=pos)
                if close:
                    portfolio.close_position(
                        pos, date=date, mid_price=pos.mark_price, reason=reason
                    )

            # 3. Signaux d'ouverture.
            signals = self.strategy.on_bar(
                date=date, spot=spot, history=history, portfolio=portfolio
            )
            for sig in signals:
                dte = (sig.expiry - date).days
                if dte <= 0:
                    continue
                quote = self.pricer.price(
                    spot=spot,
                    strike=sig.strike,
                    dte=dte,
                    iv=iv,
                    rate=self.rate,
                    is_call=sig.is_call,
                )
                portfolio.open_position(
                    date=date,
                    symbol=symbol,
                    strike=sig.strike,
                    expiry=sig.expiry,
                    is_call=sig.is_call,
                    contracts=sig.contracts,
                    mid_price=quote.price,
                )

            # 4. Enregistrement de l'equity.
            equity_dates.append(date)
            equity_values.append(portfolio.equity())

        equity_curve = pd.Series(equity_values, index=pd.DatetimeIndex(equity_dates), name="equity")
        trades = pd.DataFrame(portfolio.trades)
        return BacktestResult(
            equity_curve=equity_curve,
            trades=trades,
            initial_capital=self.initial_capital,
        )
