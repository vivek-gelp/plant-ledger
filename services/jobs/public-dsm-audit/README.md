# services/jobs/public-dsm-audit

## Purpose
Publishes public DSM audits: for each renewable generator in a regional power committee's weekly DSM account, the account's printed charges beside our block-by-block recomputation under `shared/india-dsm-rules`, per week and per day. It shows prospects, with public data only, that the ledger reproduces an official account to the rupee. First audit: TALCHER SOLAR in ERPC's account for 17-23 Nov 2025 (account net Rs 2,13,866 paid, ours Rs 2,13,867, largest block gap Rs 0.005 over 672 blocks).

It is a job, not a study under `services/research/`, because it publishes rows the web app reads.

## Inputs
A sample folder from `data/sources/rpc-dsm-accounts` (account PDF, block-wise xlsx, `source.json` with hashes and listing URL), e.g. `data/sources/rpc-dsm-accounts/samples/erpc-2025-11-17`.

## Outputs
Rows for `public_dsm_audits` and `public_dsm_audit_days` (`data/schema/004_public_dsm_audits.sql`), as an idempotent SQL upsert file (`--sql`) or written over HTTPS (`--rest`). `apps/web/scripts/make_fixture.py` also writes them to `apps/web/fixtures/public-audits.json` for builds without Supabase.

## How to run and test
```
python services/jobs/public-dsm-audit/public_dsm_audit.py data/sources/rpc-dsm-accounts/samples/erpc-2025-11-17 --sql /tmp/audits.sql
SUPABASE_URL=... SUPABASE_SERVICE_ROLE_KEY=... python services/jobs/public-dsm-audit/public_dsm_audit.py SAMPLE_DIR --rest
pytest -q services/jobs/public-dsm-audit
```
The tests check the TALCHER SOLAR totals against the printed account, that the seven days add up to the week, that a tampered PDF stops the run, and that the SQL loads twice into a throwaway Postgres and is readable without login.

## Depends on
`data/sources/rpc-dsm-accounts` (parsing and checks), `shared/india-dsm-rules` (rules engine), numpy, pandas. The service-role key only for `--rest`, from the environment, never the repo.

## How it fails
- `sha256 mismatch` or `AccountTotalsError`: a raw file changed or the PDF's own totals do not add up; the run stops and writes nothing. Re-fetch the week.
- A block gap over Rs 1 or a weekly net off by more than Rs 2 fails the tests: look first at the rule dates in `rules.json` and at the contract rate and AVC the job infers (printed in the row).
- `--rest` HTTP 401/403: wrong key or URL in the environment.

## Data freshness
Weekly accounts appear about two to three weeks after the week ends. Today one week is stored; more weeks need the raw files kept outside git first (about 6 MB a week). Public statutory data published by the RPCs.

## Owner and status
Owner: Vivek. Status: first audit built; publishing to Supabase starts after this pull request merges. A match does not move any rule to `account-matched`; that stays Vivek's call.
