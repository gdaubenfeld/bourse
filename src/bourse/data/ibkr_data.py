"""Source d'historique du sous-jacent via l'API IBKR (ib_async).

Nécessite IB Gateway ou TWS ouvert et connecté au compte paper. `ib_async` est
une dépendance optionnelle (extra `ibkr`) : on l'importe donc paresseusement.

Note : cette source concerne le SOUS-JACENT uniquement. On n'utilise
volontairement PAS l'API IBKR pour l'historique d'options (pacing, données par
contrat, flux filtré, biais de survie) — voir le README.
"""

from __future__ import annotations

import pandas as pd

from .base import UnderlyingDataProvider

# Correspondance bar_size générique -> chaîne attendue par IBKR.
_BAR_SIZE_MAP = {
    "1 day": "1 day",
    "1 hour": "1 hour",
    "5 mins": "5 mins",
    "1 min": "1 min",
}


class IBKRDataProvider(UnderlyingDataProvider):
    """Bars historiques du sous-jacent via `reqHistoricalData` (ib_async)."""

    def __init__(self, host: str = "127.0.0.1", port: int = 7497, client_id: int = 1):
        self.host = host
        self.port = port
        self.client_id = client_id

    def get_bars(
        self,
        symbol: str,
        start: str,
        end: str,
        bar_size: str = "1 day",
    ) -> pd.DataFrame:
        try:
            from ib_async import IB, Stock, util
        except ImportError as exc:  # pragma: no cover - dépend de l'extra `ibkr`
            raise ImportError(
                "ib_async n'est pas installé. Installez l'extra IBKR : pip install -e '.[ibkr]'"
            ) from exc

        if bar_size not in _BAR_SIZE_MAP:
            raise ValueError(f"bar_size non supporté : {bar_size!r}")

        # Durée demandée : IBKR attend une "durationStr" (ex: '5 Y').
        span_days = (pd.Timestamp(end) - pd.Timestamp(start)).days
        duration = self._duration_str(span_days)

        ib = IB()
        try:
            ib.connect(self.host, self.port, clientId=self.client_id)
            contract = Stock(symbol, "SMART", "USD")
            ib.qualifyContracts(contract)
            bars = ib.reqHistoricalData(
                contract,
                endDateTime=pd.Timestamp(end).strftime("%Y%m%d %H:%M:%S"),
                durationStr=duration,
                barSizeSetting=_BAR_SIZE_MAP[bar_size],
                whatToShow="TRADES",
                useRTH=True,
                formatDate=1,
            )
            df = util.df(bars)
        finally:
            ib.disconnect()

        if df is None or df.empty:
            raise ValueError(f"Aucune donnée IBKR pour {symbol} sur {start}..{end}")

        df = df.rename(columns={"date": "date"})
        df["date"] = pd.to_datetime(df["date"])
        df = df.set_index("date").sort_index()
        df = df.loc[pd.Timestamp(start):pd.Timestamp(end)]
        keep = [c for c in ("open", "high", "low", "close", "volume") if c in df.columns]
        return df[keep]

    @staticmethod
    def _duration_str(span_days: int) -> str:
        """Convertit un nombre de jours en durationStr IBKR (borné à 30 ans)."""
        years = max(1, min(30, span_days // 365 + 1))
        return f"{years} Y"
