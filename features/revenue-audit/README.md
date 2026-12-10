# features/revenue-audit

## Purpose
Independent audit: recompute weekly DSM settlement and compare with the official RPC/SLDC account; test each curtailment instruction for grid security and value the claim.

## Inputs
Ledger; PlantData (official weekly DSM account, curtailment log, grid frequency).

## Outputs
`reconcile_dsm`, `curtailment_claims`, `summary` in `revenue_audit.py`; CSVs for the claim pack.

## How to run and test
```
pytest features/revenue-audit
```

## Depends on
features/plant-ledger.

## How it fails
- Every week flagged: the DSM rule in rules.json is wrong for this plant; fix the rule, do not loosen the tolerance.
- Claims marked unknown: no frequency file uploaded.
- Voltage is not yet tested, so a 'claimable' verdict needs a lawyer's review.

## Data freshness
Official accounts weekly; rules as in shared/india-dsm-rules.

## Owner and status
Owner: Vivek (decides). Status: experimental, version 1 in build. Invoice and LPS checks are the next milestone.
