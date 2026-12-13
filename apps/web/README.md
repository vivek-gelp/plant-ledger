# apps/web

## Purpose
The Plant Ledger web app: a list of plants and each plant's morning ledger (rupees lost by cause, daily chart with a table view, repair list, wash plan, curtailment instructions, DSM weeks to query), and public DSM audits (our recomputation beside a regional power committee's published weekly account). Reads results only; never runs models.

Subfolders:
- `proxy.ts`: answers 404 for addresses with broken percent-escapes, which Next would otherwise answer with 500.
- `app/`: Next.js pages. `page.tsx` (home), `plants/[id]/` (one plant's ledger, plus `download?list=repairs|washes` CSV), `audits/[id]/` (one public DSM audit, plus `download` CSV of the day table), `error.tsx` (plain-language error with Try again), `not-found.tsx`, `layout.tsx`, `globals.css`.
- `DESIGN.md`: the recorded look (tokens, type sizes, rules such as money direction in words). Change it before changing `globals.css`.
- `lib/data.ts`: the only place that reads data, from Supabase or from `fixtures/`; pages never query directly. `lib/csv.ts` builds CSV downloads (formula-safe). `lib/rule-titles.json` is generated from `shared/india-dsm-rules/rules.json` by `scripts/make_fixture.py`; `scripts/test_rule_titles.py` fails if it is stale.
- `fixtures/`: bundled sample data for builds without Supabase, plus the SQL that loads the same rows into Supabase. Generated; do not edit by hand.
- `scripts/make_fixture.py`: regenerates `fixtures/` by running the jobs on the synthetic plant and the ERPC sample week.
- `e2e/smoke.mjs`: one Playwright smoke test per screen.

## Inputs
Supabase tables from `data/schema`, written by `services/jobs/publish-ledger` (plants) and `services/jobs/public-dsm-audit` (public audits, readable by anyone), read with `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` (public by design: row-level security lets an anonymous visitor read only the demo customer). Production builds take them from `.env.production` (the preview project's public URL and publishable key; never the service-role key). With `PL_DATA=fixture`, or without those settings, it reads `fixtures/sample.json` and `fixtures/public-audits.json`.

## Outputs
Pages `/`, `/plants/[id]` and `/audits/[id]`, deployed on Vercel (project root `apps/web`), one preview per pull request.

## How to run and test
```
cd apps/web && npm install
npm run fixture                 # rebuild fixtures/ from the sample plant and the ERPC sample week
PL_DATA=fixture npm run build && npm run smoke
npm run dev                     # http://localhost:3000
```
`npm run smoke` starts the built app and checks every screen (home, plant, public audit, not found) with Playwright; `SCREENSHOTS=dir` saves screenshots.

## Depends on
Next.js 16, React 19, @supabase/supabase-js (MIT). data/schema and services/jobs/publish-ledger for the data shapes.

## How it fails
- "plants: ...", "ledger: ..." or "public audit: ..." errors: the Supabase settings are wrong or a migration is missing; the page shows Next's error page. Check the Vercel environment variables first.
- An empty plant list for a signed-out visitor means the demo customer is missing or not `is_demo`; load it with publish-ledger.
- Fixture out of date after a column change: run `npm run fixture`; the publish-ledger tests catch schema drift first.

## Data freshness
As fresh as the last publish-ledger run. Every page shows the source and as-of date. The public preview shows only the synthetic sample plant.

## Owner and status
Owner: Vivek (decides). Status: milestone 4 preview; customer sign-in comes later.
