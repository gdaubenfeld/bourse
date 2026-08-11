"""Vérifie la connexion à IB Gateway / TWS (compte paper).

À lancer avec IB Gateway ou TWS ouvert et connecté au compte PAPER.
Ne fonctionne pas dans un environnement sans Gateway (c'est normal).

    python scripts/check_ibkr_connection.py
"""

from __future__ import annotations

import os
import sys


def main() -> int:
    try:
        from dotenv import load_dotenv

        load_dotenv()
    except ImportError:
        pass

    try:
        from ib_async import IB, Stock
    except ImportError:
        print("ib_async non installé. Faites : pip install -e '.[ibkr]'")
        return 1

    host = os.environ.get("IBKR_HOST", "127.0.0.1")
    port = int(os.environ.get("IBKR_PORT", "7497"))
    client_id = int(os.environ.get("IBKR_CLIENT_ID", "1"))

    ib = IB()
    try:
        print(f"Connexion à {host}:{port} (clientId={client_id})...")
        ib.connect(host, port, clientId=client_id, timeout=10)
    except Exception as exc:
        print(f"Échec de connexion : {exc}")
        print("Vérifiez que IB Gateway/TWS est lancé, en mode paper, API activée.")
        return 1

    try:
        server_time = ib.reqCurrentTime()
        print(f"Connecté. Heure serveur IBKR : {server_time}")

        contract = Stock("SPY", "SMART", "USD")
        ib.qualifyContracts(contract)
        print(f"Contrat qualifié : {contract.symbol} (conId={contract.conId})")

        summary = ib.accountSummary()
        net_liq = next((v.value for v in summary if v.tag == "NetLiquidation"), "?")
        print(f"NetLiquidation du compte : {net_liq}")
        print("\nConnexion paper OK ✅")
        return 0
    finally:
        ib.disconnect()


if __name__ == "__main__":
    sys.exit(main())
