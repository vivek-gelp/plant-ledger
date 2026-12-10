# services/jobs/plant-daily

## Purpose
The daily run: load and validate the upload, build the ledger, run each switched-on feature, write CSVs, the report and a run log.

## Inputs
Upload folder; optional --as-of date (runs the job as on that morning, for back-fill and back-tests).

## Outputs
ledger_daily.csv, dsm_reconciliation.csv, curtailment_claims.csv, wash_verification.csv, wash_plan.csv, repair_list.csv, morning_ledger.html, run.json.

## How to run and test
```
python services/jobs/plant-daily/plant_daily.py UPLOAD_DIR OUT_DIR [--as-of YYYY-MM-DD]
pytest services/jobs/plant-daily
```

## Depends on
data/sources/plant-uploads, features/*, apps/plant-ledger-report.

## How it fails
- Exits on IngestError with the list of upload problems.
- run.json records rule versions and timings; compare two runs' totals when numbers move.

## Data freshness
Daily. About 1 s per plant-quarter on a laptop.

## Owner and status
Owner: Vivek (decides). Status: experimental, version 1 in build. Feature switches are the FEATURES dict at the top.
