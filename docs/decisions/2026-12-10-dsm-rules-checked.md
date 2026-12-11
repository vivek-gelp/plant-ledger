# 2026-12-10: DSM rules checked against the regulation text

The first pass used secondary sources and a draft table (four bands, with a 50%/150% middle band). That was wrong and is replaced.

Checked against primary text (read through text extraction, 10 Dec 2026):
- Notified DSM Regulations 2024 (https://cercind.gov.in/regulations/192-Noti.pdf), Reg 8(4): WS sellers have three bands. Over-injection is paid at the contract rate, then 90%, then zero. Under-injection is charged at the contract rate, then 110%, then 200%.
- Note-1 volume limits for solar/hybrid: up to 31 Mar 2026, 10% and 10-15%; from 1 Apr 2026, 5% and 5-10%. The same limits are reproduced in CERC order 979/MP/2025 (2 Nov 2026).
- X trajectory for solar/hybrid, CERC order 9/SM/2025 (31 Mar 2026) para 84(a): 100, 90, 75, 55, 30, then 0 from 1 Apr 2031. Enforcement is subject to pending Delhi HC writ petitions (para 86). The SolarQuarter figures (80/60/40/20) were wrong.

Rules now carry status `text-checked`. They become `account-matched` only when the ledger reproduces an official RPC account for a real plant (milestone 1).

Not yet modelled: Reg 8(8) as substituted by the Second Amendment 2025 (infirm power before commercial operation only: zero charge for unscheduled infirm power, and for over-injection of scheduled infirm power when frequency is above 50.05 Hz; commissioned WS sellers stay under Reg 8(4), see 2026-12-10-erpc-account-vs-dsm-rules.md), and the Karnataka HC stay for its petitioners (use dsm_regime_override in plant.json).
