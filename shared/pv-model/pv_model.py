"""Expected-power model for PV plants. Public entry of shared/pv-model.

Two functions, both vectorised over numpy arrays so one call can cover
one plant for a year or 100k plants for one timestamp:

- expected_ac_kw(poa_wm2, temp_air_c, dc_kwp, ac_kw, ...)   when plane-of-array
  irradiance is measured on site (plant ledger, cleaning, fault finding).
- estimate_ac_kw_from_ghi(ghi_wm2, temp_air_c, dc_kwp, ac_kw, lat, lon, times, ...)
  when only horizontal irradiance from a weather feed is known (globe live output,
  shadow forecast). Assumes fixed tilt = |latitude|, facing the equator.

Model: PVWatts DC (pvlib) with a cell-temperature correction, flat system losses,
then clipping at inverter AC rating. Simple on purpose; the wedge is in what we do
with the residual, not in a better irradiance model.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pvlib

GAMMA_PDC = -0.0035  # 1/°C, typical mono PERC
NOCT_DELTA = 0.03    # °C per W/m2: cell temp ≈ air + 0.03 * POA (Ross model, open rack)
SYSTEM_LOSSES = 0.12  # wiring, mismatch, inverter efficiency, transformer; excludes soiling


def expected_ac_kw(poa_wm2, temp_air_c, dc_kwp, ac_kw,
                   gamma_pdc: float = GAMMA_PDC, losses: float = SYSTEM_LOSSES):
    """Expected AC power (kW) of a clean, healthy, uncurtailed array."""
    poa = np.clip(np.asarray(poa_wm2, dtype=float), 0, None)
    t_cell = np.asarray(temp_air_c, dtype=float) + NOCT_DELTA * poa
    dc = pvlib.pvsystem.pvwatts_dc(poa, t_cell, np.asarray(dc_kwp, dtype=float), gamma_pdc)
    ac = dc * (1.0 - losses)
    return np.minimum(ac, np.asarray(ac_kw, dtype=float))


def clearsky_poa(lat: float, lon: float, times: pd.DatetimeIndex,
                 tilt: float | None = None, azimuth: float | None = None) -> pd.Series:
    """Clear-sky plane-of-array irradiance (W/m2) for one site."""
    tilt = abs(lat) if tilt is None else tilt
    azimuth = (180.0 if lat >= 0 else 0.0) if azimuth is None else azimuth
    loc = pvlib.location.Location(lat, lon)
    cs = loc.get_clearsky(times)
    sp = loc.get_solarposition(times)
    poa = pvlib.irradiance.get_total_irradiance(tilt, azimuth, sp["apparent_zenith"], sp["azimuth"],
                                                cs["dni"], cs["ghi"], cs["dhi"])
    return poa["poa_global"].fillna(0.0).clip(lower=0)


def solar_position(times, lat, lon):
    """Vectorised solar zenith and azimuth (degrees), NOAA approximation (~0.1 deg).

    times, lat, lon broadcast together, so N plants x 1 time or 1 plant x N times both work.
    """
    t = pd.DatetimeIndex(np.ravel(times))
    if t.tz is None:
        t = t.tz_localize("UTC")
    t = t.tz_convert("UTC")
    shape = np.broadcast(np.empty(len(t)).reshape(np.shape(times) or (len(t),)), lat, lon).shape
    doy = np.broadcast_to(t.dayofyear.to_numpy().reshape(np.shape(times) or (len(t),)), shape)
    hour = np.broadcast_to((t.hour + t.minute / 60 + t.second / 3600).to_numpy().reshape(np.shape(times) or (len(t),)), shape)
    lat_r = np.radians(np.broadcast_to(lat, shape))
    lon = np.broadcast_to(lon, shape)
    g = 2 * np.pi / 365 * (doy - 1 + (hour - 12) / 24)
    eqt = 229.18 * (0.000075 + 0.001868 * np.cos(g) - 0.032077 * np.sin(g)
                    - 0.014615 * np.cos(2 * g) - 0.040849 * np.sin(2 * g))
    decl = (0.006918 - 0.399912 * np.cos(g) + 0.070257 * np.sin(g) - 0.006758 * np.cos(2 * g)
            + 0.000907 * np.sin(2 * g) - 0.002697 * np.cos(3 * g) + 0.00148 * np.sin(3 * g))
    tst = hour * 60 + eqt + 4 * lon
    ha = np.radians(tst / 4 - 180)
    cos_z = np.sin(lat_r) * np.sin(decl) + np.cos(lat_r) * np.cos(decl) * np.cos(ha)
    zen = np.degrees(np.arccos(np.clip(cos_z, -1, 1)))
    sin_z = np.sin(np.radians(zen))
    cos_az = np.where(sin_z > 1e-6, (np.sin(decl) - np.sin(lat_r) * cos_z) / (np.cos(lat_r) * sin_z + 1e-12), 1.0)
    az = np.degrees(np.arccos(np.clip(cos_az, -1, 1)))
    az = np.where(ha > 0, 360 - az, az)
    return zen, az


def estimate_ac_kw_from_ghi(ghi_wm2, temp_air_c, dc_kwp, ac_kw, lat, lon, times):
    """Vectorised AC estimate (kW) from GHI for many plants at once.

    Arguments broadcast together (e.g. 100k plants at one timestamp, or one plant over a
    year). Assumes fixed tilt = |lat| facing the equator, Erbs split, isotropic sky.
    Error is about 10-15% per block: fine for a map, not for DSM settlement.
    """
    zen, azi = solar_position(times, lat, lon)
    t = pd.DatetimeIndex(np.ravel(times))
    doy = np.broadcast_to(t.dayofyear.to_numpy().reshape(np.shape(times) or (len(t),)), zen.shape)
    ghi = np.clip(np.broadcast_to(np.asarray(ghi_wm2, dtype=float), zen.shape), 0, None)
    erbs = pvlib.irradiance.erbs(ghi, zen, doy)
    lat_b = np.broadcast_to(np.asarray(lat, dtype=float), zen.shape)
    tilt = np.abs(lat_b)
    surf_az = np.where(lat_b >= 0, 180.0, 0.0)
    poa = pvlib.irradiance.get_total_irradiance(tilt, surf_az, zen, azi,
                                                erbs["dni"], ghi, erbs["dhi"])["poa_global"]
    poa = np.where(zen < 90, np.nan_to_num(np.asarray(poa, dtype=float)), 0.0)
    return expected_ac_kw(poa, temp_air_c, dc_kwp, ac_kw)
