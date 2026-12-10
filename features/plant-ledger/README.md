# features/plant-ledger

## Purpose
The core of the product: rupees lost per day, split into DSM penalty (forecast error, curtailment, plant losses), soiling, faults, inverter outages, curtailment and unexplained.

## Inputs
PlantData from data/sources/plant-uploads.

## Outputs
`build(data) -> Ledger` with `blocks`, `days`, `scb_daily`, `inv_daily`; used by every other feature.

## How to run and test
```
pytest features/plant-ledger
```

## Depends on
shared/pv-model, shared/india-dsm-rules.

## How it fails
- Large 'unexplained' share: irradiance sensor fault or wrong plant.json ratings; compare POA with clear sky.
- Soiling reads 0 for 30 days after a big rain: the reference level resets; expected.
- No SCB data: faults are only found at inverter level.

## Data freshness
Runs on whatever the upload holds; the report shows the data's as-of date.

## Owner and status
Owner: Vivek (decides). Status: experimental, version 1 in build.
