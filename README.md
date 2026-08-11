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

## Lancer un backtest / une comparaison

```bash
cp config/config.example.yaml config/config.yaml   # personnaliser si besoin

# Une seule stratégie :
python -m bourse.cli backtest --config config/config.example.yaml

# Comparer plusieurs stratégies + benchmark buy-and-hold :
python -m bourse.cli compare --config config/config.example.yaml
```

Sortie `backtest` : métriques dans le terminal + `output/equity_curve.csv`,
`output/trades.csv`. Sortie `compare` : tableau comparatif + `output/summary.csv`
+ `output/comparison.png` (courbes d'equity superposées).

Option `--split YYYY-MM-DD` : sépare in-sample / out-of-sample (garde-fou
anti-surapprentissage).

### Ce que montre le comparatif (données synthétiques, illustratif)

```
                     Rdt   CAGR Sharpe   MaxDD  vs B&H
cash_secured_put   +4.7%  +0.9%   0.16  -10.4%  +15.9%
covered_call       +1.2%  +0.2%   0.09  -25.3%  +12.3%
buy_and_hold      -11.1%  -2.3%  -0.02  -34.3%   +0.0%
bull_call_spread  -28.0%  -6.1%  -1.11  -30.6%  -16.8%
long_call         -35.5%  -8.1%  -0.79  -39.1%  -24.3%
```

Ordre conforme à la théorie : **l'achat de calls nus saigne** (theta + prime de
risque de variance), le spread limite la casse, et **la vente de prime**
(cash-secured put, covered call) **encaisse la VRP et bat le buy-and-hold**.
Chiffres synthétiques, pour la démonstration relative — à rejouer sur données
réelles chez toi.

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
│   ├── bs_pricer.py       Black-Scholes-Merton (dividende) + greeks
│   ├── vol_model.py       IV = vol réalisée + prime de risque de variance + skew
│   ├── contracts.py       grille réaliste (strikes discrets, échéances cotées)
│   ├── synthetic_data.py  générateur GBM (offline, reproductible)
│   ├── yfinance_data.py   historique sous-jacent gratuit
│   └── ibkr_data.py       historique sous-jacent via ib_async
├── backtest/      # moteur offline sur historique
│   ├── engine.py          boucle événementielle (pas de look-ahead)
│   ├── portfolio.py       trades multi-jambes (options + actions), mark-to-market
│   ├── costs.py           commissions + slippage dépendant de la liquidité
│   └── comparison.py      harnais multi-stratégies + benchmark
├── strategies/    # logique de trading (interface dans base.py)
│   ├── long_call.py         achat de call sur momentum
│   ├── bull_call_spread.py  spread haussier à débit
│   ├── cash_secured_put.py  vente de put (encaisse la VRP)
│   ├── covered_call.py      actions + vente de call
│   ├── buy_and_hold.py      benchmark
│   └── registry.py          nom -> classe
├── metrics/       # Sharpe, Sortino, Calmar, drawdown, profit factor...
├── execution/     # forward paper trading IBKR (SÉPARÉ du backtest)
└── cli.py         # point d'entrée (backtest | compare)
```

### Le pricing est-il honnête ?

Le pricer valorise à la **volatilité implicite**, pas réalisée : `vol_model.py`
ajoute la **prime de risque de variance** (VRP, `iv > réalisée`) et le **skew**.
C'est essentiel — sans ça, l'achat de calls apparaît trompeusement bon marché.
Les dividendes entrent dans Black-Scholes-Merton (`bs_pricer.py`).

### Ajouter une stratégie

Hériter de `strategies.base.Strategy`, implémenter `on_bar` (émet des
`TradeSignal` = jambes options/actions) et `should_close` (sorties au niveau du
trade), puis l'enregistrer dans `strategies/registry.py`.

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
