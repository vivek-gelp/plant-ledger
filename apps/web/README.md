# apps/web

## Purpose
The Plant Ledger web app: a list of plants and each plant's morning ledger (rupees lost by cause, daily chart with a table view, repair list, wash plan, curtailment instructions, DSM weeks to query). Reads results only; never runs models.

## Inputs
Supabase tables from `data/schema`, written by `services/jobs/publish-ledger`, read with `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` (public by design: row-level security lets an anonymous visitor read only the demo customer). Production builds take them from `.env.production` (the preview project's public URL and publishable key; never the service-role key). With `PL_DATA=fixture`, or without those settings, it reads `fixtures/sample.json`.

## Outputs
Pages `/` and `/plants/[id]`, deployed on Vercel (project root `apps/web`), one preview per pull request.

## How to run and test
```
cd apps/web && npm install
npm run fixture                 # rebuild fixtures/sample.json and sample-load.sql from the sample plant
PL_DATA=fixture npm run build && npm run smoke
npm run dev                     # http://localhost:3000
```
`npm run smoke` starts the built app and checks every screen (home, plant, not found) with Playwright; `SCREENSHOTS=dir` saves screenshots.

## Depends on
Next.js 16, React 19, @supabase/supabase-js (MIT). data/schema and services/jobs/publish-ledger for the data shapes.

## How it fails
- "plants: ..." or "ledger: ..." errors: the Supabase settings are wrong or a migration is missing; the page shows Next's error page. Check the Vercel environment variables first.
- An empty plant list for a signed-out visitor means the demo customer is missing or not `is_demo`; load it with publish-ledger.
- Fixture out of date after a column change: run `npm run fixture`; the publish-ledger tests catch schema drift first.

## Data freshness
As fresh as the last publish-ledger run. Every page shows the source and as-of date. The public preview shows only the synthetic sample plant.

## Owner and status
Owner: Vivek (decides). Status: milestone 4 preview; customer sign-in comes later.
