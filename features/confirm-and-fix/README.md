# features/confirm-and-fix

## Purpose
Turns the ledger's fault findings into a repair list ranked by rupees per day, with the likely fault named, and checks after repair that the output came back.

## Inputs
Ledger (`scb_daily`), plant.json (strings per SCB).

## Outputs
`flags`, `outages`, `recovery_check` in `confirm_fix.py`; repair_list.csv.

## How to run and test
```
pytest features/confirm-and-fix
```

## Depends on
features/plant-ledger.

## How it fails
- No flags at all on a real plant: SCB data missing or every SCB on an inverter equally bad (peer method cannot see it); check inverter-level PI.
- Wrong 'strings open' count: strings per SCB missing in plant.json (default 24).

## Data freshness
Daily, from the ledger.

## Owner and status
Owner: Vivek (decides). Status: experimental, version 1 in build. Phone thermal capture app is a later milestone; the parts-built drone is parked.
