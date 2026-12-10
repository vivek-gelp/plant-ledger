import numpy as np
import pandas as pd

import pv_model


def test_expected_clips_at_ac_rating():
    out = pv_model.expected_ac_kw([0, 500, 1000, 1200], 25, dc_kwp=1200, ac_kw=1000)
    assert out[0] == 0
    assert out[2] <= 1000 and out[3] == 1000
    assert 400 < out[1] < 600


def test_temperature_lowers_output():
    cool, hot = pv_model.expected_ac_kw(800, [10, 45], dc_kwp=1000, ac_kw=2000)
    assert hot < cool


def test_solar_position_noon_jodhpur():
    # 21 Jun 2026, solar noon at 72E is about 07:06 UTC; zenith ≈ |26.3 - 23.4| ≈ 3 deg
    zen, az = pv_model.solar_position(pd.DatetimeIndex(["2026-06-21 07:06"], tz="UTC"), 26.3, 72.0)
    assert zen[0] < 5


def test_many_plants_one_time_is_vectorised():
    n = 100_000
    rng = np.random.default_rng(0)
    lat = rng.uniform(8, 32, n)
    lon = rng.uniform(68, 90, n)
    t = pd.DatetimeIndex(["2026-03-15 06:30"], tz="UTC")
    kw = pv_model.estimate_ac_kw_from_ghi(800, 30, 1000, 800, lat, lon, t)
    assert kw.shape == (n,)
    assert np.isfinite(kw).all() and kw.max() <= 800 and kw.mean() > 300


def test_night_is_zero():
    kw = pv_model.estimate_ac_kw_from_ghi(0, 20, 1000, 800, 26.0, 72.0,
                                          pd.DatetimeIndex(["2026-03-15 20:00"], tz="UTC"))
    assert kw[0] == 0
