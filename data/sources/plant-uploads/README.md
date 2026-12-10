# data/sources/plant-uploads

## Purpose
Reads and validates the files a plant owner uploads (15-min meter, schedule, inverter and SCB power, weather station, logs). A bad upload stops the run with every problem listed.

## Inputs
A folder in the format of `docs/contracts/plant-data.md`.

## Outputs
`load(folder) -> PlantData` in `plant_uploads.py`, every frame indexed by 15-min block start in IST.

## How to run and test
```
pytest data/sources/plant-uploads
```

## Depends on
pandas. Fixtures from data/sources/sample-plant.

## How it fails
- `IngestError: upload failed validation` lists each file and problem (missing columns, duplicates, off-grid timestamps, out-of-range values).
- Missing SCB, frequency or cleaning files are warnings, shown on the report, and switch off the checks that need them.
- Blocks with metered export but no reading for some inverter produce a warning with the count and the first timestamp. They do not stop the load, because real exports always have gaps.

## Data freshness
Customer data under contract, read-only. Daily upload in version 1; inverter API adapters (Huawei SmartPVMS, Sungrow iSolarCloud) will be sibling folders that write the same files.

## Owner and status
Owner: Vivek (decides). Status: experimental, version 1 in build.
