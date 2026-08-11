"""Modélisation des coûts de transaction (options et actions).

Sur options le bid-ask est large et s'élargit hors-monnaie et près de l'échéance :
ignorer les coûts rend n'importe quel backtest trompeusement rentable. On
modélise donc :
  - une commission fixe par contrat (modèle IBKR) ;
  - un slippage = fraction d'un demi-spread bid-ask *dépendant de la liquidité*.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

# 1 contrat d'option = 100 titres du sous-jacent.
CONTRACT_MULTIPLIER = 100


@dataclass(frozen=True)
class CostModel:
    """Paramètres de coûts (voir `config.example.yaml`)."""

    commission_per_contract: float = 0.65
    slippage_spread_fraction: float = 0.5
    # Spread option = base * (1 + otm_factor*|ln(K/S)|) * (1 + short_dte_factor si DTE court).
    spread_pct_base: float = 0.04
    spread_otm_factor: float = 2.0
    spread_short_dte_days: int = 7
    spread_short_dte_factor: float = 1.0
    # Actions : spread réduit + commission par action.
    stock_spread_pct: float = 0.0005
    stock_commission_per_share: float = 0.005

    def option_spread_pct(self, spot: float, strike: float, dte: float) -> float:
        """Spread bid-ask estimé (fraction du prix) selon moneyness et DTE."""
        log_m = abs(math.log(strike / spot)) if spot > 0 and strike > 0 else 0.0
        pct = self.spread_pct_base * (1.0 + self.spread_otm_factor * log_m)
        if dte < self.spread_short_dte_days:
            pct *= 1.0 + self.spread_short_dte_factor
        return pct

    def fill_price(self, mid_price: float, is_buy: bool, spread_pct: float) -> float:
        """Prix d'exécution après slippage sur le demi-spread.

        On paie plus cher à l'achat, on reçoit moins à la vente.
        """
        half_spread = 0.5 * spread_pct * mid_price
        slip = self.slippage_spread_fraction * half_spread
        return mid_price + slip if is_buy else mid_price - slip

    def commission(self, contracts: int) -> float:
        """Commission totale pour `contracts` contrats d'option (par transaction)."""
        return self.commission_per_contract * abs(contracts)

    def stock_commission(self, shares: int) -> float:
        return self.stock_commission_per_share * abs(shares)
