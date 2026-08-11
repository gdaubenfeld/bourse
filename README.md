# bourse — backtesting de stratégies d'options (calls)

Backtester des stratégies d'options sur historique, puis les valider en
**forward paper trading** sur le compte démo IBKR, avant tout capital réel.

```
backtest historique  →  forward paper trading (IBKR paper)  →  capital réel
```

## ⚠️ Deux idées reçues corrigées dès le départ

1. **IBKR ne backteste pas.** Le compte démo/paper IBKR fait du *forward paper
   trading* en temps réel (ordres simulés sur le marché live), **pas** du
   backtest sur historique. Ici, backtest et exécution paper sont deux modules
   distincts (`backtest/` vs `execution/`).

2. **La donnée d'options historique est le vrai obstacle.** L'API IBKR la
   fournit mal (pacing 60 req/10 min, par contrat seulement, flux filtré, biais
   de survie). En v1 on **synthétise** donc le prix des calls via Black-Scholes à
   partir de l'historique du **sous-jacent** (gratuit, immédiat). C'est une
   approximation — l'architecture est *pluggable* pour brancher plus tard un vrai
   fournisseur (Polygon.io / ORATS / CBOE) via l'interface `OptionPricer`.

3. **Un backtest ment facilement.** Coûts et slippage sont modélisés dès le
   départ (`backtest/costs.py`) : sur options le bid-ask domine le résultat.

## Installation

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e '.[dev]'          # backtest + tests (sans IBKR)
pip install -e '.[dev,ibkr]'     # + connexion IBKR (ib_async)
```

## Lancer un backtest

```bash
cp config/config.example.yaml config/config.yaml   # personnaliser si besoin
python -m bourse.cli backtest --config config/config.example.yaml
```

Sortie : métriques (rendement, CAGR, Sharpe, max drawdown, win rate) dans le
terminal + `output/equity_curve.csv`, `output/trades.csv`, `output/equity_curve.png`.

Sources de données (`data_source` dans la config) :

- `synthetic` — mouvement brownien géométrique, **hors-ligne et reproductible**
  (ni réseau ni Gateway). Idéal pour développer/tester le pipeline.
- `yfinance` — historique réel gratuit (défaut ; nécessite un accès réseau).
- `ibkr` — API IBKR (IB Gateway/TWS requis).

## Connexion IBKR paper

1. Lancer IB Gateway ou TWS en mode **paper**, activer l'API (port 7497).
2. `cp .env.example .env` et adapter host/port/clientId.
3. Tester : `python scripts/check_ibkr_connection.py`

## Architecture

```
src/bourse/
├── data/          # sources de données + pricing d'options (interfaces dans base.py)
│   ├── base.py            UnderlyingDataProvider, OptionPricer (ABC)
│   ├── bs_pricer.py       pricing synthétique Black-Scholes + greeks
│   ├── yfinance_data.py   historique sous-jacent gratuit
│   └── ibkr_data.py       historique sous-jacent via ib_async
├── backtest/      # moteur offline sur historique
│   ├── engine.py          boucle événementielle (pas de look-ahead)
│   ├── portfolio.py       positions, cash, mark-to-market
│   └── costs.py           commissions + slippage
├── strategies/    # logique de trading (interface dans base.py)
│   └── long_call.py       exemple : achat de call sur momentum
├── metrics/       # Sharpe, drawdown, win rate...
├── execution/     # forward paper trading IBKR (SÉPARÉ du backtest)
└── cli.py         # point d'entrée
```

### Ajouter une stratégie

Hériter de `strategies.base.Strategy`, implémenter `on_bar` (signaux d'ouverture)
et `should_close` (sorties), puis l'enregistrer dans `cli._STRATEGIES`.

### Brancher un vrai fournisseur de données d'options

Implémenter `data.base.OptionPricer` en lisant des chaînes d'options réelles
(prix/IV/greeks) au lieu de Black-Scholes. Aucune modification du moteur requise.

## Tests & qualité

```bash
pytest
ruff check .
```

## Limites assumées de la v1

- Pricing synthétique ≠ marché réel (skew, vol implicite, dividendes ignorés).
- Une stratégie rentable en backtest ne prouve rien : valider en paper trading
  avant tout capital réel.
- La stratégie `long_call` est un exemple pédagogique, pas une recommandation.

> Ce projet est un outil de recherche/backtesting. Rien ici n'est un conseil en
> investissement. Le trading d'options comporte un risque de perte totale.
