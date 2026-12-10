# 2026-12-10: Separate databases; products share through APIs, not code

Vivek decided, in the project chat on 10 Dec 2026, answering the pre-merge review:
1. "Separate": each product has its own database. Plant Ledger's is a Supabase project in the
   Mumbai region holding customer data only. Public data (the world's plants, grid) stays in
   the globe product's database. A customer plant links to the globe by `globe_plant_id`.
2. "Instead of shared code do a API or MCP pull": no product installs another product's code
   (no git-URL dependencies, so the commit-vs-tag question no longer arises). The product that
   owns a thing serves it through an HTTP API, with an MCP server over the same endpoints for
   agents, and the others pull from it.

What this means here:
- `shared/` folders are internal to Plant Ledger. `shared/pv-model` lost its packaging file and
  the GHI estimate written for the globe (nothing called it).
- Plant Ledger pulls the forecast from the forecasting product's API
  (`docs/contracts/forecast.md`, client in `data/sources/forecast-api`) and, when needed, plant
  records from the globe's API (`docs/contracts/plant-data.md`).
- Plant Ledger will serve the DSM rules (`shared/india-dsm-rules/rules.json`) read-only at
  `GET /v1/dsm-rules` for the other products, when one of them needs them.
- Every contract has a test in the consumer that fails if the other side's shape drifts.
- Endpoints are versioned (`/v1/`); a breaking change is a new version, the old one kept for
  90 days. Tokens live in environment settings (`FORECAST_API_URL`, `FORECAST_API_TOKEN`,
  `GLOBE_API_URL`), never in the repo.

Replaces the "installed by git URL pinned to a tag" line in 2026-12-10-one-repo-per-product.md.
