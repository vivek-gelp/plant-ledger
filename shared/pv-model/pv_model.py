"""Expected-power model for PV plants. Public entry of shared/pv-model.

- expected_ac_kw(poa_wm2, temp_air_c, dc_kwp, ac_kw, ...)   from plane-of-array irradiance
  measured on site (plant ledger, cleaning, fault finding). Vectorised over numpy arrays.
- clearsky_poa(...) for the synthetic sample plant.

Internal to Plant Ledger. Other products do not import this code: per Vivek's decision of
10 Dec 2026 (docs/decisions/2026-12-10-separate-databases-apis-not-shared-code.md), products
share results through APIs, never code.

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


