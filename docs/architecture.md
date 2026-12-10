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

Shared with other products (separate repos): `shared/pv-model` is offered to the globe product; the forecast comes from the forecasting product (docs/contracts/forecast.md). Cross-repo sharing is by git URL pinned to a tag.
