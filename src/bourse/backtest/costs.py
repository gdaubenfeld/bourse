"""Modélisation des coûts de transaction sur options.

Sur options le bid-ask est large : ignorer les coûts rend n'importe quel
backtest trompeusement rentable. On modélise donc dès le départ :
  - une commission fixe par contrat (modèle IBKR),
  - un slippage = fraction du demi-spread bid-ask estimé.
"""

from __future__ import annotations

from dataclasses import dataclass

# 1 contrat d'option = 100 titres du sous-jacent.
CONTRACT_MULTIPLIER = 100


@dataclass(frozen=True)
class CostModel:
    """Paramètres de coûts (voir `config.example.yaml`)."""

    commission_per_contract: float = 0.65
    slippage_spread_fraction: float = 0.5
    spread_pct_of_price: float = 0.05

    def fill_price(self, mid_price: float, is_buy: bool) -> float:
        """Prix d'exécution effectif après slippage sur le demi-spread.

        On paie plus cher à l'achat, on reçoit moins à la vente.
        """
        half_spread = 0.5 * self.spread_pct_of_price * mid_price
        slip = self.slippage_spread_fraction * half_spread
        return mid_price + slip if is_buy else mid_price - slip

    def commission(self, contracts: int) -> float:
        """Commission totale pour `contracts` contrats (par transaction)."""
        return self.commission_per_contract * abs(contracts)
