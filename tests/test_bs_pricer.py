"""Tests de cohérence du pricing Black-Scholes."""

import math

from bourse.data.bs_pricer import BlackScholesPricer

PRICER = BlackScholesPricer()


def test_put_call_parity():
    # C - P = S - K * exp(-rT)
    spot, strike, dte, iv, rate = 100.0, 100.0, 30, 0.20, 0.04
    call = PRICER.price(spot, strike, dte, iv, rate, is_call=True).price
    put = PRICER.price(spot, strike, dte, iv, rate, is_call=False).price
    t = dte / 365.0
    expected = spot - strike * math.exp(-rate * t)
    assert abs((call - put) - expected) < 1e-6


def test_put_call_parity_with_dividend():
    # Avec dividende q : C - P = S*exp(-qT) - K*exp(-rT)
    spot, strike, dte, iv, rate, q = 100.0, 100.0, 45, 0.22, 0.04, 0.013
    call = PRICER.price(spot, strike, dte, iv, rate, is_call=True, q=q).price
    put = PRICER.price(spot, strike, dte, iv, rate, is_call=False, q=q).price
    t = dte / 365.0
    expected = spot * math.exp(-q * t) - strike * math.exp(-rate * t)
    assert abs((call - put) - expected) < 1e-6


def test_dividend_lowers_call():
    # Un dividende plus élevé réduit la valeur d'un call.
    base = PRICER.price(100.0, 100.0, 60, 0.20, 0.04, is_call=True, q=0.0).price
    with_div = PRICER.price(100.0, 100.0, 60, 0.20, 0.04, is_call=True, q=0.03).price
    assert with_div < base


def test_call_bounds():
    # 0 <= call <= spot
    spot, strike, dte, iv, rate = 100.0, 110.0, 60, 0.25, 0.04
    call = PRICER.price(spot, strike, dte, iv, rate, is_call=True).price
    assert 0.0 <= call <= spot


def test_intrinsic_at_expiry():
    # À l'échéance, un call ITM vaut sa valeur intrinsèque.
    q = PRICER.price(120.0, 100.0, 0, 0.20, 0.04, is_call=True)
    assert abs(q.price - 20.0) < 1e-9
    # OTM à l'échéance vaut 0.
    q_otm = PRICER.price(90.0, 100.0, 0, 0.20, 0.04, is_call=True)
    assert q_otm.price == 0.0


def test_call_delta_between_0_and_1():
    q = PRICER.price(100.0, 100.0, 30, 0.20, 0.04, is_call=True)
    assert 0.0 <= q.greeks.delta <= 1.0
    # ATM ~ 0.5 (légèrement au-dessus avec le drift).
    assert 0.45 < q.greeks.delta < 0.65


def test_price_increases_with_vol():
    low = PRICER.price(100.0, 100.0, 30, 0.10, 0.04, is_call=True).price
    high = PRICER.price(100.0, 100.0, 30, 0.40, 0.04, is_call=True).price
    assert high > low


def test_gamma_and_vega_positive():
    q = PRICER.price(100.0, 100.0, 30, 0.20, 0.04, is_call=True)
    assert q.greeks.gamma > 0
    assert q.greeks.vega > 0
