# data/sources/sample-plant

## Purpose
A synthetic 50 MW plant in western Rajasthan with known, injected problems, so every feature is tested against the truth before real data arrives.

## Inputs
Seed and date range.

## Outputs
Upload-format files plus `_truth.json` (faults, trip, skipped washes, grid-security curtailments, wrong DSM week, soiling rates).

## How to run and test
```
python data/sources/sample-plant/sample_plant.py /tmp/sample
pytest data/sources/sample-plant
```

## Depends on
shared/pv-model, shared/india-dsm-rules.

## How it fails
- If a feature test fails after changing this generator, check `_truth.json` first: the injected events moved.

## Data freshness
Synthetic. Not real plant behaviour: monsoon, rain and dust storms are simple random draws.

## Owner and status
Owner: Vivek (decides). Status: experimental, version 1 in build.
