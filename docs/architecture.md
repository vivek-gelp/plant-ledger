# Architecture

```
data/sources/plant-uploads ─┐                       ┌─ features/revenue-audit ──┐
data/sources/sample-plant ──┴─> features/plant-ledger ┼─ features/cleaning-planner ┼─> apps/plant-ledger-report
                                     │                └─ features/confirm-and-fix ─┘          │
shared/pv-model, shared/india-dsm-rules (used by all)                                         │
services/jobs/plant-daily runs the chain once a day and writes outputs + run.json ────────────┘
```

Dependencies run one way: sources → features → apps. Features talk only through `features/plant-ledger`'s Ledger object; each can be deleted by deleting its folder and its switch in `services/jobs/plant-daily`.

Next (milestone 4): outputs go to Supabase (Mumbai region) tables in `data/schema/`, a Next.js app on Vercel (`apps/web`) reads them through row-level security, and the job runs on a schedule (GitHub Actions first, a queue when a run passes 10 minutes).

Other products (separate repos, separate databases): nothing is shared as code. Plant Ledger pulls the forecast from the forecasting product's API (docs/contracts/forecast.md, client in data/sources/forecast-api) and plant records from the globe's API (docs/contracts/plant-data.md). It will serve its DSM rules read-only at `GET /v1/dsm-rules` when another product needs them. See docs/decisions/2026-12-10-separate-databases-apis-not-shared-code.md.
