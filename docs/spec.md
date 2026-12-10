# Plant Ledger: version 1 spec

**What it is.** Every morning, the owner of an Indian solar plant sees how many rupees the plant lost yesterday, why, and what to do: which strings to fix, which blocks to wash, which curtailment to claim, which DSM weeks to query.

**Combines four validated ideas** (dossiers in the project's `ideas/` folder): plant twin (as the daily deviation-and-loss report), revenue leak finder (independent DSM audit and claim pack), cleaning optimizer (sensorless soiling, wash verification, rain-aware plan), thermal inspection (confirm-and-fix loop; drone parked).

## In
- One of Vivek's plants, from file uploads (format: docs/contracts/plant-data.md). Read-only.
- Daily ledger: DSM penalty per 15-min block under the rule in force, split into forecast error, curtailment and plant losses; lost energy split into soiling, faults, outages, curtailment, unexplained.
- Audit: weekly DSM recomputation vs the official account; curtailment instructions tested for grid security and valued at the PPA rate.
- Cleaning: soiling per inverter block, wash verification, 7-day rain-aware wash plan within the daily wash cap.
- Confirm-and-fix: SCB/string repair list ranked by rupees per day, likely fault named, recovery check after repair.
- Morning report (static HTML, emailed) and CSV claim pack.

## Out (by name)
Live SCADA, inverter APIs, submitting schedules, equipment control, state DSM regimes other than the pilot's, wind, invoice/LPS checks (next), phone thermal app (next), 3D twin (next), drones, multi-plant portfolios, automatic filing.

## Success measure (counted on the pilot plant's real data)
Any two of: money found ≥ 0.5% of annual revenue (DSM overcharges + curtailment that counsel confirms is compensable + unverified washes + fault losses fixed); weekly DSM recomputation within 1% of the official account for ≥ 90% of weeks; O&M confirms ≥ 5 faults we flagged first; cleaning back-test ≥ Rs 5 lakh per 100 MW per year.

## Stop condition
Under 0.2% of revenue found on two plants, or DSM recomputation cannot be matched to the official account after rule fixes.

## Date
Measure 4 weeks after the pilot plant's data arrives.
