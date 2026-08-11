"""Tests des modèles de volatilité (VRP, skew)."""

import numpy as np
import pandas as pd

from bourse.data.vol_model import RealizedVolModel, VRPVolModel, realized_vol


def _bars(sigma=0.20, n=60, seed=1):
    rng = np.random.default_rng(seed)
    dt = 1 / 252
    rets = rng.normal(0, sigma * np.sqrt(dt), n)
    closes = 100 * np.exp(np.cumsum(rets))
    return pd.DataFrame({"close": closes}, index=pd.date_range("2020-01-01", periods=n, freq="B"))


def test_realized_vol_recovers_sigma():
    bars = _bars(sigma=0.25, n=500)
    rv = realized_vol(bars, window=250)
    assert 0.18 < rv < 0.32  # estimation bruitée mais dans le bon ordre de grandeur


def test_vrp_adds_premium_over_realized():
    bars = _bars(sigma=0.20)
    realized = RealizedVolModel(window=20).iv(100.0, 100.0, 30, bars)
    vrp = VRPVolModel(window=20, vrp_points=0.03, skew_slope=0.0).iv(100.0, 100.0, 30, bars)
    assert abs(vrp - (realized + 0.03)) < 1e-9


def test_skew_makes_otm_puts_more_expensive():
    bars = _bars(sigma=0.20)
    model = VRPVolModel(window=20, vrp_points=0.03, skew_slope=-0.15)
    iv_low = model.iv(100.0, 90.0, 30, bars)   # put OTM (K < S)
    iv_high = model.iv(100.0, 110.0, 30, bars)  # call OTM (K > S)
    assert iv_low > iv_high
