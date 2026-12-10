# 2026-12-10: ERPC weekly account vs the DSM rules (TALCHER SOLAR, 17 to 23 Nov 2025)

First check of `shared/india-dsm-rules` against an official account. Source: ERPC "DSM, SRAS, TRAS and SCUC Accounts for the period from 17.11.2025 to 23.11.2025" (issued 2 Dec 2025) and its block-wise data workbook, both fetched from erpc.gov.in on 10 Dec 2026 and kept untouched in `data/sources/rpc-dsm-accounts/samples/erpc-2025-11-17/`.

TALCHER SOLAR is the only RE generator in the Eastern Region account. Inputs taken from the account itself: contract rate Rs 9,350/MWh (workbook column "Contract Rate (RE Gen)"); available capacity 10 MW, inferred because the account's deviation % equals deviation MWh / 2.5 MWh in every block (not printed as such).

| | Payable (Rs) | Receivable (Rs) | Net (Rs) |
|---|---:|---:|---:|
| ERPC account (week total) | 2,72,902 | 59,036 | -2,13,866 |
| From day totals only (net deviation x contract rate) | not possible | not possible | -2,11,338 |
| Rules engine on the 15-min rows (`cerc-dsm-2024-solar`) | 2,72,902 | 59,035 | -2,13,867 |

- Day totals alone miss the week by Rs 2,528 (1.2%). The gap is zero on days where every block stays inside the ±10% band and grows on days with blocks beyond it (Rs 2,262 on 23 Nov). Gross payable and receivable cannot be rebuilt from day totals at all, because each day mixes under- and over-injection blocks.
- With the 15-min rows the engine reproduces all 672 blocks to within half a paisa, and its deviation % equals the account's in every block. This week exercised the first band (649 blocks), the second band (22 blocks) and the third band for under-injection (1 block). It did not exercise over-injection beyond 10%.
- Night drawal (347 blocks, schedule 0, small negative actual) is charged at the contract rate as under-injection, Rs 17,037 this week; the engine does the same.
- 5 over-injection blocks had frequency above 50.05 Hz (13:00 on 17 Nov, 08:45 on 19 Nov, 08:45 and 15:30 on 20 Nov, 14:30 on 23 Nov) and ERPC paid them at the contract rate (Rs 3,333). That is correct: Reg 8(8) as substituted by the Second Amendment (https://cercind.gov.in/regulations/199-GAZ.pdf, notified 25 June 2025, in force 1 July 2025, clause read directly on 10 Dec 2026) is headed "Charges for injection of infirm power". Its clause (4) zeroes, above 50.05 Hz, only charges "for injection of infirm power or for deviation of scheduled infirm power after the successful trial run by way of over injection". It applies before commercial operation only and leaves Reg 8(4) for commissioned WS sellers unchanged. Not modelled, and out of scope until a pre-COD plant is onboarded.

Decision: no rule status changes from this check. `cerc-dsm-2024-solar` stays `text-checked`. Whether one week of one 10 MW plant (with AvC inferred, and over-injection beyond 10% untested) is enough to mark it `account-matched` is Vivek's call; the coordinator's brief for this work said not to mark it. The FY2027 rule (±5% band, from 1 Apr 2026) has not been checked against any account yet; the next step is an ERPC week after April 2026.
