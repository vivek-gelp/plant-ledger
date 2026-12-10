# shared/pv-model

## Purpose
Expected AC power of a clean, healthy, uncurtailed PV array, from irradiance and temperature. Every loss in the ledger is measured against this.

## Inputs
Arrays of plane-of-array irradiance (W/m2) and air temperature; DC and AC ratings.

## Outputs
`expected_ac_kw(...)` and `clearsky_poa(...)` (for the sample plant) in `pv_model.py`.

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

## Data freshness
Not a data source. Model constants (temperature coefficient, system losses) are in the file header.

## Owner and status
Owner: Vivek (decides). Status: experimental, version 1 in build. Internal to Plant Ledger: other products do not import it (docs/decisions/2026-12-10-separate-databases-apis-not-shared-code.md).
