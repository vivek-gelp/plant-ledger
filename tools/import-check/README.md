# tools/import-check

## Purpose
Enforces the folder rules in CLAUDE.md: dependencies run one way (shared, then data/sources, then features, then apps, then services/jobs), features do not import each other, and a folder is imported only through its public entry file. Runs in CI.

## Inputs
Every `.py` file under shared, data/sources, features, apps and services/jobs.

## Outputs
Exit code 1 and one line per problem, with file and line; `import check: 0 problem(s)` when clean.

## How to run and test
`python tools/import-check/import_check.py` and `pytest -q tools/import-check`.

## Depends on
Python standard library only (ast).

## How it fails
A line such as `features/x/x.py:12: data/sources may not import features/y` names the import to move. Tests may wire several folders but still use entry files. A file that must cross tiers goes in `EXEMPT` in the script with its reason; today only `apps/web/scripts/make_fixture.py`, which runs the jobs to write the bundled sample data.

## Data freshness
Not a data source.

## Owner and status
Owner: Vivek. Status: live from the public DSM audit pull request.
