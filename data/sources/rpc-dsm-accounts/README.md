# data/sources/rpc-dsm-accounts

## Purpose
Reads the weekly DSM (deviation settlement) accounts that the regional power committees publish, so the ledger and the DSM rules can be checked against official numbers. ERPC (Eastern Region) first. Public statutory data, not customer data.

## Inputs
- ERPC weekly account PDF, "DSM, SRAS, TRAS and SCUC Accounts for the period from ... to ...", from https://www.erpc.gov.in/dsm-rras-fras-and-sced-accts.
- Optionally the "Data Files" workbook published beside it (`DSM_Blockwise_Data_<from>-<to>.xlsx`): one sheet per entity with 15-min actual, schedule, deviation %, payable, receivable and the RE contract rate.
- `source.json` beside the files: URL, fetch time (UTC), server Last-Modified, sha256 and size of each raw file. Raw files are kept exactly as downloaded.

Sample: `samples/erpc-2025-11-17/` (week 17 to 23 Nov 2025, fetched 10 Dec 2026).

## Outputs
`rpc_dsm_accounts.py`:
- `parse_weekly_pdf(path)` → `WeeklyAccount` with `summary` (Rs, per entity and section, columns B to E), `daywise` (date, entity, section, schedule/actual/SRAS/deviation MWh, DSM payable/receivable Rs), `week_totals`, `printed_totals`, `source`. `.solar()` gives the RE generator rows (TALCHER SOLAR in ERPC).
- `load_blockwise_xlsx(path, entity)` → 15-min frame indexed by block start (Asia/Kolkata).
- `check_blockwise_against_account(blocks, acct, entity)`: block sums must equal the PDF's day rows.
- `compare_with_rules(acct, entity, contract_rate, avc_mw, blocks=None)`: account vs `shared/india-dsm-rules`, from day totals (approximate) and, when blocks are given, block by block. Changes no rule status.
- `fetch_erpc_week(week_start, out_dir)`: downloads one week's PDF and workbook with `source.json`.

## How to run and test
```
pytest -q data/sources/rpc-dsm-accounts
python data/sources/rpc-dsm-accounts/rpc_dsm_accounts.py                 # parse the sample, print the TALCHER SOLAR comparison
python -c "import sys; sys.path.insert(0,'data/sources/rpc-dsm-accounts'); import rpc_dsm_accounts as r; r.fetch_erpc_week('2025-11-24', '/tmp/erpc-week')"
```
Tests run on the real ERPC files in `samples/`: raw files unchanged (sha256), TALCHER SOLAR day rows equal to values typed from the PDF, the totals check passes and stops on each kind of tampering, block sums equal the PDF, and the rules engine reproduces every 15-min block.

## Depends on
pdfplumber (MIT) for PDF text and word positions; openpyxl (MIT) through pandas for the workbook; pandas, numpy; `shared/india-dsm-rules` for the comparison. Network access to erpc.gov.in only for `fetch_erpc_week`.

## How it fails
`AccountTotalsError` stops the parse, listing every mismatch, when:
- an entity's day rows do not add up to its printed Week total (MWh within 0.001 per day; rupees within Rs 1 per day, since day rows are rounded);
- Week total rupees differ from the summary's payable B / receivable C (printed in Rs lakh to 5 decimals, i.e. to the rupee);
- summary rows do not add up to the printed Total, or Total D/E differ from Payable To / Receivable From The Pool, or final D/E are not B minus C;
- an entity is missing a day, or an RE generator has no day rows;
- the block-wise sheet is not whole days, or its day sums differ from the PDF.
`verify_raw` raises if a raw file's sha256 no longer matches `source.json`. `fetch_erpc_week` raises `LookupError` if no account with that start date is listed. ERPC download links carry a per-visit encrypted token, so the stored URL may stop working; find the file again from `listing_url` by its title.
A blank schedule cell (seen for infirm power) is read as 0 with `schedule_blank = True`.

## Data freshness
ERPC publishes each week's account about 8 to 10 days after the week ends and sometimes issues a revised account months later (the 17 to 23 Nov 2025 week was revised on 13 Mar 2026 for DVC, GRIDCO, NR and WR; TALCHER SOLAR unchanged). The sample is the original issue of 2 Dec 2025. Each output carries the period and fetch time from `source.json`.

## Owner and status
Owner: Vivek (decides). Status: experimental. ERPC layout only; NRPC, WRPC, SRPC and NERPC layouts are not handled yet. Result of the first check is in docs/decisions/2026-12-10-erpc-account-vs-dsm-rules.md.
