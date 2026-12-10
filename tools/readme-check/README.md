# tools/readme-check

## Purpose
Enforces the framework rule that every folder has a README with the eight required headings. Runs in CI.

## Inputs
The repository tree.

## Outputs
Exit code 1 and a list of folders with missing READMEs or headings.

## How to run and test
`python tools/readme-check/readme_check.py`

## Depends on
Python standard library only.

## How it fails
Lists each folder and the missing heading; add it in the same pull request as the code.

## Data freshness
Not a data source.

## Owner and status
Owner: Vivek. Status: live.
