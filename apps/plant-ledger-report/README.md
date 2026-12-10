# apps/plant-ledger-report

## Purpose
The version-1 screen: one static HTML morning ledger per plant per day, readable on a phone, that can be emailed.

## Inputs
The context dict built by services/jobs/plant-daily.

## Outputs
`render(ctx) -> str` in `plant_ledger_report.py`.

## How to run and test
```
python services/jobs/plant-daily/plant_daily.py /tmp/sample /tmp/out --as-of 2026-05-26
open /tmp/out/morning_ledger.html
pytest apps/plant-ledger-report
```

## Depends on
Outputs of features/*; no imports from data/sources.

## How it fails
- Blank sections say why (no flags, no claims) instead of hiding.
- Chart colours follow a validated palette with dark mode; hover a bar segment for its value.

## Data freshness
Shows the data source and as-of date at the top.

## Owner and status
Owner: Vivek (decides). Status: experimental, version 1 in build. Replaced by the Next.js web app (apps/web) in a later milestone.
