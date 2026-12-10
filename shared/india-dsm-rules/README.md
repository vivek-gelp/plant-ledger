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
- Status per rule: `text-checked` (matches the notified regulation and orders) or `account-matched` (also reproduces an official RPC/SLDC weekly account). No rule is `account-matched` yet; the reconciliation on a real plant settles it.
- Karnataka HC stay petitioners: set `dsm_regime_override` in plant.json.

## Data freshness
Rules change by CERC order. Sources per rule are in rules.json. Checked 10 Dec 2026 against the notified DSM Regulations 2024 (Reg 6(2), 8(4)), CERC order 9/SM/2025 (X trajectory) and order 979/MP/2025; see docs/decisions/2026-12-10-dsm-rules-checked.md.

## Owner and status
Owner: Vivek (decides). Status: experimental, version 1 in build.
