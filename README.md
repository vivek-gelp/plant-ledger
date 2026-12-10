# Plant Ledger

Every morning, the owner of an Indian solar plant sees how many rupees the plant lost yesterday, why, and what to do about it: which strings to fix, which blocks to wash, which curtailment to claim, which DSM weeks to query with the RPC.

Sold per plant. Independent of the forecaster and the O&M contractor. Read-only: it never controls equipment or submits schedules.

## Try it on the synthetic plant

```
pip install -r requirements.txt
python data/sources/sample-plant/sample_plant.py /tmp/sample
python services/jobs/plant-daily/plant_daily.py /tmp/sample /tmp/out --as-of 2026-05-26
open /tmp/out/morning_ledger.html
pytest -q
```

## Where things are

| Folder | What it does |
|---|---|
| `data/sources/plant-uploads` | Reads and validates a plant's uploaded exports |
| `data/sources/sample-plant` | Synthetic plant with known injected problems, for tests |
| `data/schema` | Database tables (draft) |
| `shared/pv-model` | Expected power from irradiance (also offered to the globe product) |
| `shared/india-dsm-rules` | Dated DSM rules and per-block charge maths |
| `features/plant-ledger` | Daily rupees lost, split by cause |
| `features/revenue-audit` | DSM reconciliation and curtailment claims |
| `features/cleaning-planner` | Soiling, wash verification, rain-aware wash plan |
| `features/confirm-and-fix` | Repair list ranked by rupees, recovery check |
| `apps/plant-ledger-report` | The morning ledger page |
| `services/jobs/plant-daily` | The daily run |
| `tools/readme-check` | CI check that every folder README is complete |

Scope: `docs/spec.md`. How the folders fit: `docs/architecture.md`. Scale plan: `docs/scale.md`. Decisions: `docs/decisions/`. Data contracts: `docs/contracts/`.
