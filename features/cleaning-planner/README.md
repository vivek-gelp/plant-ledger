# features/cleaning-planner

## Purpose
Reads dust from the plant's own output (no sensor), checks that every billed wash actually recovered output, and plans washes around the rain forecast within the contract's wash budget.

## Inputs
Ledger (per-inverter performance index and soiling), cleaning log, rain forecast, cost per wash and daily wash cap from plant.json.

## Outputs
`verify_washes`, `soiling_rates`, `wash_plan` in `cleaning_planner.py`.

## How to run and test
```
pytest features/cleaning-planner
```

## Depends on
features/plant-ledger.

## How it fails
- 'cannot tell' rows: rain or a plant-wide change on the wash day; expected.
- Plan says wash everything: check cost_per_wash_inr in plant.json.

## Data freshness
Rain forecast: upload in version 1; Open-Meteo (paid commercial plan) or IMD later, via the forecasting product.

## Owner and status
Owner: Vivek (decides). Status: experimental, version 1 in build. Gate: 12-month back-test on real data must show at least Rs 5 lakh per 100 MW a year.
