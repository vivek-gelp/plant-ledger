# shared/pv-model

## Purpose
Expected AC power of a clean, healthy, uncurtailed PV array, from irradiance and temperature. Every loss in the ledger is measured against this, and the globe product can call the vectorised GHI estimate for many plants at once.

## Inputs
Arrays of plane-of-array irradiance (W/m2) and air temperature, or GHI plus lat/lon/time; DC and AC ratings.

## Outputs
`expected_ac_kw(...)`, `estimate_ac_kw_from_ghi(...)`, `clearsky_poa(...)`, `solar_position(...)` in `pv_model.py`.

## How to run and test
```
pip install -r requirements.txt
pytest shared/pv-model
```

## Depends on
pvlib (BSD-3), numpy, pandas. No other folder.

## How it fails
- Night or missing irradiance gives 0, not NaN.
- Wrong DC/AC ratings show up as a performance index far from 0.85-0.95 in the ledger: check plant.json first.
- The GHI estimate is ±10-15% per block; never use it for DSM money.

## Data freshness
Not a data source. Model constants (temperature coefficient, system losses) are in the file header.

## Owner and status
Owner: Vivek (decides). Status: experimental, version 1 in build. Shared with other products by git URL pinned to a tag (see docs/decisions).
