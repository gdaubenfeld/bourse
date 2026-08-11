"""Source d'historique du sous-jacent via yfinance (gratuit, sans Gateway IBKR)."""

from __future__ import annotations

import pandas as pd

from .base import UnderlyingDataProvider


class YFinanceDataProvider(UnderlyingDataProvider):
    """Récupère des bars journalières via yfinance.

    yfinance est pratique pour démarrer sans IB Gateway ouvert. Pour du live ou
    de l'intraday fiable, on basculera sur `IBKRDataProvider`.
    """

    def get_bars(
        self,
        symbol: str,
        start: str,
        end: str,
        bar_size: str = "1 day",
    ) -> pd.DataFrame:
        import yfinance as yf

        if bar_size != "1 day":
            raise ValueError(
                f"YFinanceDataProvider ne gère que '1 day' pour l'instant (reçu: {bar_size!r})"
            )

        df = yf.download(
            symbol,
            start=start,
            end=end,
            interval="1d",
            auto_adjust=True,
            progress=False,
        )
        if df.empty:
            raise ValueError(f"Aucune donnée yfinance pour {symbol} sur {start}..{end}")

        # yfinance peut renvoyer des colonnes multi-index (symbol au 2e niveau).
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)

        df = df.rename(columns=str.lower)
        df.index = pd.to_datetime(df.index)
        df.index.name = "date"
        keep = [c for c in ("open", "high", "low", "close", "volume") if c in df.columns]
        return df[keep].sort_index()
