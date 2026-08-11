"""Exécution paper (forward testing) via IBKR — SÉPARÉ du backtest.

⚠️ Ce module ne backteste rien. Il envoie de vrais ordres au compte PAPER IBKR,
en temps réel, sur le marché live simulé. C'est l'étape *après* qu'un backtest
historique soit concluant :

    backtest historique  ->  forward paper trading (ici)  ->  capital réel

`ib_async` est une dépendance optionnelle (extra `ibkr`), importée paresseusement.
Nécessite IB Gateway / TWS ouvert et connecté au compte paper (port 7497).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class IBKRPaperTrader:
    """Fin wrapper autour d'ib_async pour passer des ordres sur options (paper)."""

    host: str = "127.0.0.1"
    port: int = 7497  # paper TWS
    client_id: int = 2  # distinct du client_id data pour éviter les collisions

    def __post_init__(self) -> None:
        self._ib = None

    def connect(self) -> None:
        try:
            from ib_async import IB
        except ImportError as exc:  # pragma: no cover - dépend de l'extra `ibkr`
            raise ImportError(
                "ib_async n'est pas installé. Installez l'extra IBKR : pip install -e '.[ibkr]'"
            ) from exc
        self._ib = IB()
        self._ib.connect(self.host, self.port, clientId=self.client_id)

    def disconnect(self) -> None:
        if self._ib is not None:
            self._ib.disconnect()
            self._ib = None

    def buy_call(
        self,
        symbol: str,
        strike: float,
        expiry: str,      # format IBKR "YYYYMMDD"
        contracts: int = 1,
        exchange: str = "SMART",
        currency: str = "USD",
    ) -> object:
        """Passe un ordre marché d'achat de call sur le compte paper.

        Retourne l'objet Trade d'ib_async (statut, fills, etc.).
        """
        if self._ib is None:
            raise RuntimeError("Non connecté. Appeler connect() d'abord.")

        from ib_async import MarketOrder, Option

        option = Option(symbol, expiry, strike, "C", exchange, currency=currency)
        self._ib.qualifyContracts(option)
        order = MarketOrder("BUY", contracts)
        trade = self._ib.placeOrder(option, order)
        self._ib.sleep(1)  # laisse le temps au statut de remonter
        return trade

    def positions(self) -> list:
        """Positions courantes du compte paper."""
        if self._ib is None:
            raise RuntimeError("Non connecté. Appeler connect() d'abord.")
        return self._ib.positions()
