# shared/india-dsm-rules

## Purpose
Dated, versioned DSM (deviation settlement) rules for Indian solar sellers and the per-block charge maths. A regulation change or court stay is a new row in `rules.json`, not a code change.

## Inputs
`rules.json`; a frame of 15-min blocks with actual_mwh, schedule_mwh, avc_mw; contract rate; optional regime override per plant.

## Outputs
`block_charges(...)` in `dsm_rules.py`: deviation %, rule id, penalty vs a perfect schedule, signed settlement.

## How to run and test
```
pytest shared/india-dsm-rules
```

## Depends on
numpy, pandas.

## How it fails
- `LookupError: no DSM rule covers <date>`: add the rule for that period to rules.json.
- Every rule is `unverified` until its band edges and rates are checked against the notified CERC text; the reconciliation with the RPC weekly account is the test that settles it.
- Karnataka HC stay petitioners: set `dsm_regime_override` in plant.json.

## Data freshness
Rules change by CERC order. Sources per rule are in rules.json. Checked 10 Dec 2026: SOR192 (draft WS table), JSA summary of the 31 Mar 2026 order (X trajectory conflicts with SolarQuarter's; to confirm).

## Owner and status
Owner: Vivek (decides). Status: experimental, version 1 in build.
