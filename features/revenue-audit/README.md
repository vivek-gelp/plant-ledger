# features/revenue-audit

## Purpose
Independent audit: recompute weekly DSM settlement and compare with the official RPC/SLDC account; test each curtailment instruction for grid security and value the claim.

## Inputs
Ledger; PlantData (official weekly DSM account, curtailment log, grid frequency).

## Outputs
`reconcile_dsm`, `curtailment_claims`, `summary`, `claim_pack` in `revenue_audit.py`. The claim pack is one evidence CSV (block by block: schedule, actual, potential, curtailed MWh, grid Hz, rupees) and one printable page per claimable event, written to `claim-pack/` by the daily job.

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
- `ValueError: claim pack ... does not add up`: the evidence rows do not sum to the claim; a ledger change broke curtailment accounting. Nothing is written for that event.

## Data freshness
Official accounts weekly; rules as in shared/india-dsm-rules.

## Owner and status
Owner: Vivek (decides). Status: experimental, version 1 in build. Invoice and LPS checks are the next milestone.
