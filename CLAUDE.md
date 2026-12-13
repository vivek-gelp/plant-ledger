# CLAUDE.md: rules for working in Plant Ledger

## Purpose
Daily rupee ledger for Indian solar plants: DSM penalty and lost energy split by cause, independent DSM audit and curtailment claims, sensorless cleaning plan with wash verification, and a confirm-and-fix repair list. Scope is `docs/spec.md`; change the spec before changing scope.

## Stack
Python 3.12 (numpy, pandas, pvlib) for data and features. Later: Supabase Postgres in the Mumbai region (tables in `data/schema`), Next.js on Vercel for `apps/web`, scheduled runs in GitHub Actions. Boring technology everywhere except the wedge (cost attribution and the rules engine).

## Run and test
```
pip install -r requirements.txt
pytest -q                                   # all tests; root conftest.py puts each folder's entry on the path
ruff check .                                # lint
python tools/readme-check/readme_check.py   # every folder README has the 8 headings
python tools/import-check/import_check.py   # one-way dependencies, entry files only
python data/sources/sample-plant/sample_plant.py /tmp/sample
python services/jobs/plant-daily/plant_daily.py /tmp/sample /tmp/out --as-of 2026-05-26
```

## Folder rules
- One folder per data source, feature, app and job, each with a README holding: Purpose; Inputs; Outputs; How to run and test; Depends on; How it fails; Data freshness; Owner and status. CI fails otherwise.
- Dependencies run one way: data/sources → features → apps; shared/ may be used by all; services/jobs wires them together.
- Import a folder only through its public entry file (named after the folder, e.g. `plant_ledger.py`), never its internals. Features do not import each other. `tools/import-check` enforces both in CI.
- A one-off study (a backtest, an account comparison) goes in `services/research/<study>/`, not `services/jobs`; jobs are things that run on a schedule or publish.
- A feature can be deleted by deleting its folder and its switch in `services/jobs/plant-daily`.
- Other products (globe, forecasting) live in their own repos and databases. Never install or copy their code: pull what you need through their versioned API (or MCP), with a contract in `docs/contracts/` and a contract test in the consuming folder. See `docs/decisions/2026-12-10-separate-databases-apis-not-shared-code.md`.
- Tests and sample data live in the folder they test. Shared fixtures (the synthetic plant) are in the root `conftest.py`.

## Build rules
- One milestone or one coherent feature per pull request, opened as a draft and reviewed (code review and security review) before merge. Hold pushes until the batch is ready (Vercel Hobby allows 100 deployments a day per account). See `docs/decisions/2026-12-11-batch-prs.md`.
- Every parser and calculation has tests on real or synthetic sample files with known truth; one smoke test per screen; a bug fix starts with a failing test.
- Secrets live in environment settings, never in the repo. Customer data never goes in the repo.
- A preview per pull request; production changes only by merging to main.
- Data: keep raw uploads untouched with upload date; validate on ingest and stop on failure; every output shows its source and as-of date; PDF extraction (DSM accounts, invoices) is checked against the PDF's own totals.
- DSM and PPA rules are dated data in `shared/india-dsm-rules/rules.json` with source links; never hard-code a band or rate in code. A rule's status moves from `text-checked` to `account-matched` only when the ledger reproduces an official account; no claim is filed on a rule that is not account-matched without a person's review.
- Read-only towards plants: no equipment control, no schedule submission. Data hosted in India (CEA cyber rules for 50 MW+ from 1 Apr 2027).
- A milestone is done when tests pass and the deployed preview (or the generated report) shows it, with a link or screenshot.
- One thread per milestone, started from the spec and the dossiers.
- Decisions a later session would have to ask again go in `docs/decisions/`. Dropping a rule needs its reason written there.

## Upstream projects (depend, not fork)
pvlib (BSD-3-Clause), numpy (BSD-3), pandas (BSD-3), pdfplumber (MIT, PDF accounts), openpyxl (MIT, Excel). RdTools (MIT) is the planned soiling cross-check; not yet used. Candidates with triggers (pvanalytics, solar-data-tools, PVOps, CAMS, NASA POWER) are in `docs/decisions/2026-12-10-upstream-candidates.md`; add each here with its licence when adopted.
