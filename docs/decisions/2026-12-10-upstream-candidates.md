# 2026-12-10: Open-source tools and data to adopt, and when

From the project's rival tools and data sources briefing (10 Dec 2026,
https://claude.ai/artifact/1UW34QNJTiEqoi9nT2w41v), which Vivek asked to feed into each product.
Each one is adopted in its own small PR, in its own folder or behind the folder that uses it, only
when its trigger is met, and its licence is checked on its own repository then and added to
"Upstream projects" in CLAUDE.md. Nothing below is installed yet.

| Candidate | Licence (per briefing) | What it does for Plant Ledger | Adopt when |
| --- | --- | --- | --- |
| pvanalytics (pvlib org) | MIT | Data-quality checks before any calculation: gaps, stuck values, clipping, clear-sky days. Builds on the data-gap handling added for the pre-merge review | First real plant upload (milestone 1), inside `data/sources/plant-uploads` validation |
| CAMS solar radiation history (Copernicus, via cdsapi) | Copernicus licence, free | Satellite irradiance to catch pyranometer drift, which today would show as soiling or "unexplained" | Milestone 1, as `data/sources/cams-irradiance`; network host must be allowed |
| solar-data-tools (SLAC) | BSD-2 | Soiling and capacity change from power alone, for a plant with no working pyranometer; also a cross-check on our soiling estimate alongside RdTools | First pilot plant whose irradiance sensor is missing or fails the CAMS check |
| NASA POWER | CC BY 4.0, no key | Fallback rain and irradiance when the plant has no rain gauge. ERA5 rain and CAMS dust stay the main cleaning inputs | Cleaning planner on real data, when the plant has no rain log |
| PVOps (Sandia) | BSD-3 | Repair list: mine O&M ticket text, classify I-V curve faults | A pilot shares O&M tickets or I-V traces |
| Open-Meteo Himawari-9 live irradiance | Paid for commercial use | Same-day irradiance check | Not in v1; only if CAMS's 2-day delay proves too slow and the plan is budgeted |

Commercial rivals named in the briefing: Prescinto, Teqo, SenseHawk, Power Factors, TGS PowerView.
None offers an independent DSM audit, which stays the wedge.
