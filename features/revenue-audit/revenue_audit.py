"""Independent audit: DSM reconciliation and curtailment review. Public entry of features/revenue-audit.

- reconcile_dsm(ledger, official): our weekly DSM settlement vs the RPC/SLDC weekly account.
  A week differing by more than 1% of its gross settlement or Rs 10,000 is flagged.
- curtailment_claims(data, ledger): each logged instruction with its issuer, stated reason, the
  grid frequency during it, and the energy and rupees at stake. Nothing here is called
  "claimable": in-band frequency does not show a curtailment was commercial, because most
  grid-security curtailment in India is for line loading, which frequency does not show. An
  instruction is "worth reviewing" only when frequency stayed in band AND the instruction does not
  state a grid-security reason. Voltage and line loading are not checked (no data in v1).
  Lost energy follows the PPA's own deemed-generation formula when plant.json gives one
  (`ppa_deemed_generation`), otherwise the model's expected output.
  Law: Electricity (Promotion of Generation from Must-Run Power Plants) Rules 2021, rule 3;
  APTEL, Tanot Wind Power Ventures v. RERC & Ors, Appeal No. 108 of 2018, 11 Sep 2025: para 181
  (five conditions, adopted from Appeal 197 of 2019 para 135; PARA_181_CONDITIONS below), para 186
  (the 50.05 Hz threshold; para 187 prints "50.5 Hz", read as a typo) and para 187 (compensation).
  The pack tests only the frequency condition; counsel checks the other four.
- claim_pack(...): an evidence CSV and a printable page per instruction worth reviewing, for counsel.
Invoice and payment checks are planned for the next milestone (no invoice data yet).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

FREQ_BAND = (49.90, 50.05)
TOL_ABS_INR = 10_000
TOL_REL = 0.01
MODEL_METHOD = "model: expected output at the day's soiling and faults"
# words in an instruction's stated reason that claim grid security; such instructions are not put
# up for review on frequency alone (the reason itself may still be contested by counsel)
GRID_SECURITY_WORDS = ("grid security", "security", "transmission", "line loading", "overload", "congestion",
                       "constraint", "n-1", "contingency", "voltage", "frequency", "outage", "safety", "evacuation")
JUDGMENT = {
    "name": "Tanot Wind Power Ventures Pvt. Ltd. v. Rajasthan Electricity Regulatory Commission & Ors",
    "number": "APTEL Appeal No. 108 of 2018", "date": "11 Sep 2025",
    "url": "https://aptel.gov.in/sites/default/files/2025-09/Judgement%20in%20Appeal%20No.%20108%20of%202018.pdf",
    "paras": "181 (curtailment is not for grid security when all five conditions below hold; test adopted from "
             "APTEL Appeal No. 197 of 2019, 2 Aug 2021, para 135), 186 (frequency threshold 50.05 Hz; frequency "
             "became the only test there because margin data was incomplete) and 187 (compensation for "
             "unlawful curtailment; it prints 50.5 Hz, which reads as a typo for 50.05)",
}
# Para 181: all must hold for a curtailment not to be for grid security. Plant Ledger checks only the first.
PARA_181_CONDITIONS = (
    "Grid frequency between 49.90 and 50.05 Hz",
    "Voltage within 380 to 420 kV on 400 kV lines, or 198 to 245 kV on 220 kV lines",
    "No network overloading or transmission constraint",
    "Margin available to back down conventional generation",
    "The state was overdrawing or buying short-term power while backing down its own sources",
)


def reconcile_dsm(ledger, official: pd.DataFrame | None) -> pd.DataFrame | None:
    if official is None:
        return None
    b = ledger.blocks
    wk = b.index.tz_localize(None).to_period("W-SUN").start_time
    ours = b["dsm_settlement_inr"].groupby(wk).sum().rename("ours_inr")
    gross = b["dsm_settlement_inr"].abs().groupby(wk).sum()
    off = official.set_index("week_start")["dsm_charge_inr"].rename("official_inr")
    r = pd.concat([ours, off], axis=1).dropna()
    r["difference_inr"] = r["official_inr"] - r["ours_inr"]
    tol = np.maximum(TOL_ABS_INR, TOL_REL * gross.reindex(r.index).fillna(0))
    r["flag"] = r["difference_inr"].abs() > tol
    r["note"] = np.where(r["flag"], np.where(r["difference_inr"] < 0, "official account charges more than the rules give: query with RPC",
                                             "official account pays more than the rules give: check before relying on it"), "")
    r.index.name = "week_start"
    return r


def _stated_grid_security(reason: str) -> bool:
    r = (reason or "").lower()
    return any(w in r for w in GRID_SECURITY_WORDS)


def _claimed_blocks(data, ledger, start, end) -> tuple[pd.Series, str]:
    """Energy at stake per block inside the instruction, and the method used.

    With `ppa_deemed_generation` = {"method": "average_hourly", "period": "month" | "contract_year",
    "hours": "daylight" | "all", "subtract_actual": bool, "clause": "..."} the PPA's own formula is
    used: average metered generation per hour in the period (curtailed blocks excluded) times the
    hours curtailed, less what was generated if the clause says so. Otherwise the model's estimate.
    """
    b = ledger.blocks
    m = (b.index >= start) & (b.index < end)
    rule = data.plant.get("ppa_deemed_generation")
    if not rule:
        return b.loc[m, "loss_curtailment_mwh"], MODEL_METHOD
    if rule.get("method") != "average_hourly":
        raise ValueError(f"ppa_deemed_generation method {rule.get('method')!r} not supported")
    freq = {"month": "M", "contract_year": "Y-MAR"}[rule.get("period", "month")]
    period = b.index.tz_localize(None).to_period(freq) == pd.Timestamp(start).tz_localize(None).to_period(freq)
    counted = (b["poa_wm2"] > 0) if rule.get("hours", "daylight") == "daylight" else pd.Series(True, index=b.index)
    free = period & ~b["curtailed"].to_numpy() & counted.to_numpy()
    per_block = b.loc[free, "actual_mwh"].sum() / max(free.sum(), 1)  # MWh per 15-min block
    deemed = counted[m].astype(float) * per_block
    if rule.get("subtract_actual", True):
        deemed = deemed - b.loc[m, "actual_mwh"]
    return deemed, rule.get("clause", "PPA deemed-generation clause")


def curtailment_claims(data, ledger, tariff_inr_kwh: float | None = None) -> pd.DataFrame:
    tariff = tariff_inr_kwh or data.plant["contract_rate_inr_kwh"]
    b = ledger.blocks
    rows = []
    for _, ev in data.curtailment_log.iterrows():
        m = (b.index >= ev["start"]) & (b.index < ev["end"])
        blocks, method = _claimed_blocks(data, ledger, ev["start"], ev["end"])
        lost = max(float(blocks.sum()), 0.0)
        issuer = str(ev.get("issued_by", "") or "").strip() or "issuer not recorded"
        reason = str(ev.get("reason", "") or "").strip() or "not stated"
        stated_gs = _stated_grid_security(reason)
        if data.frequency is not None:
            f = data.frequency["hz"].reindex(b.index[m])
            f_mean, f_min, f_max = float(f.mean()), float(f.min()), float(f.max())
            in_band = FREQ_BAND[0] <= f_min and f_max <= FREQ_BAND[1]
        else:
            f_mean = f_min = f_max = np.nan
            in_band = None
        if in_band is None:
            verdict = "unknown: no frequency data"
        elif not in_band:
            verdict = "likely grid security: frequency left the 49.90-50.05 Hz band"
        elif stated_gs:
            verdict = (f"grid security stated by {issuer} ('{reason}'): frequency in band does not contradict it; "
                       "ask for the line-loading record before contesting")
        else:
            verdict = (f"worth reviewing: frequency stayed in band and {issuer} stated no grid-security reason "
                       f"('{reason}'); voltage and line loading not checked")
        review = bool(in_band) and not stated_gs
        rows.append({"start": ev["start"], "end": ev["end"], "instructed_mw": ev.get("instructed_mw"),
                     "issued_by": issuer, "reason": reason, "lost_mwh": round(lost, 2), "lost_energy_method": method,
                     "freq_min_hz": round(f_min, 3), "freq_max_hz": round(f_max, 3), "freq_mean_hz": round(f_mean, 3),
                     "grid_security": (not in_band) if in_band is not None else None,
                     "review_value_inr": round(lost * tariff * 1000, 0) if review else 0.0,
                     "dsm_penalty_inr": round(float(b.loc[m, "dsm_penalty_inr"].sum()), 0),
                     "verdict": verdict,
                     "basis": f"Must-Run Rules 2021 r.3; {JUDGMENT['number']} ({JUDGMENT['date']}) paras 181, 187"})
    return pd.DataFrame(rows)


def summary(recon: pd.DataFrame | None, claims: pd.DataFrame) -> dict:
    return {
        "dsm_weeks_checked": 0 if recon is None else int(len(recon)),
        "dsm_weeks_flagged": 0 if recon is None else int(recon["flag"].sum()),
        "dsm_overcharged_inr": 0.0 if recon is None else float(-recon.loc[recon["flag"] & (recon["difference_inr"] < 0), "difference_inr"].sum()),
        "curtailment_events": int(len(claims)),
        "curtailment_review_inr": float(claims["review_value_inr"].sum()) if len(claims) else 0.0,
        "curtailment_dsm_penalty_inr": float(claims["dsm_penalty_inr"].sum()) if len(claims) else 0.0,
    }


def claim_pack(data, ledger, claims: pd.DataFrame, out_dir) -> list:
    """Write one evidence CSV and one printable page per instruction worth reviewing, for counsel.

    Each CSV row is one 15-min block inside the instruction: schedule, metered actual, the
    plant's potential that block (expected output at its current soiling and fault level),
    curtailed energy, grid frequency and rupees at the PPA rate. The CSV's total must equal
    the row's lost_mwh (model or PPA formula); a mismatch raises instead of writing a pack that disagrees with itself.
    """
    import html
    from pathlib import Path

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    tariff = data.plant["contract_rate_inr_kwh"]
    b = ledger.blocks
    written = []
    for _, c in claims[claims["review_value_inr"] > 0].iterrows():
        m = (b.index >= c["start"]) & (b.index < c["end"])
        claimed, method = _claimed_blocks(data, ledger, c["start"], c["end"])
        ev = pd.DataFrame({
            "block_start": b.index[m].strftime("%Y-%m-%d %H:%M"),
            "schedule_mwh": b.loc[m, "schedule_mwh"].round(4).to_numpy(),
            "actual_mwh": b.loc[m, "actual_mwh"].round(4).to_numpy(),
            "potential_mwh": (b.loc[m, "actual_mwh"] + claimed).round(4).to_numpy(),
            "curtailed_mwh": claimed.round(4).to_numpy(),
            "grid_hz": (data.frequency["hz"].reindex(b.index[m]).round(3).to_numpy() if data.frequency is not None else np.nan),
        })
        ev["claim_inr"] = (ev["curtailed_mwh"] * tariff * 1000).round(0)
        if abs(ev["curtailed_mwh"].sum() - c["lost_mwh"]) > 0.02:
            raise ValueError(f"claim pack for {c['start']} does not add up: {ev['curtailed_mwh'].sum():.2f} vs {c['lost_mwh']:.2f} MWh")
        tag = pd.Timestamp(c["start"]).strftime("%Y%m%d-%H%M")
        csv_path = out / f"curtailment-{tag}.csv"
        ev.to_csv(csv_path, index=False)
        rows = "".join(f"<tr><td>{r.block_start[11:]}</td><td>{r.schedule_mwh:.3f}</td><td>{r.actual_mwh:.3f}</td>"
                       f"<td>{r.potential_mwh:.3f}</td><td>{r.curtailed_mwh:.3f}</td><td>{r.grid_hz:.3f}</td><td>{r.claim_inr:,.0f}</td></tr>"
                       for r in ev.itertuples())
        page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Curtailment to review {tag}</title>
<style>body{{font:13px/1.45 system-ui,sans-serif;max-width:780px;margin:24px auto;color:#111}}table{{border-collapse:collapse;width:100%}}
td,th{{border-bottom:1px solid #ddd;padding:4px 6px;text-align:right}}td:first-child,th:first-child{{text-align:left}}h1{{font-size:18px}}
@media print{{body{{margin:0}}}}</style></head><body>
<h1>Curtailment to review: {html.escape(data.plant['name'])}, {pd.Timestamp(c['start']).strftime('%d %b %Y %H:%M')} to {pd.Timestamp(c['end']).strftime('%H:%M')}</h1>
<p><b>Status: worth reviewing, not yet a claim.</b> Instruction: cap {c['instructed_mw']} MW, issued by {html.escape(str(c['issued_by']))},
stated reason: {html.escape(str(c['reason']))}. Grid frequency stayed between {c['freq_min_hz']} and {c['freq_max_hz']} Hz (band 49.90 to 50.05 Hz).
In-band frequency alone does not show the curtailment was commercial: line loading and voltage have not been checked,
and the issuer's own log should be requested before anything is filed.</p>
<p><b>Energy at stake: {c['lost_mwh']:.2f} MWh, worth Rs {c['review_value_inr']:,.0f} at the PPA rate of Rs {tariff}/kWh.</b>
Method: {html.escape(method)}.</p>
<p>Law to review: Electricity (Promotion of Generation from Must-Run Power Plants) Rules 2021, rule 3; {html.escape(JUDGMENT['name'])},
<a href="{JUDGMENT['url']}">{JUDGMENT['number']}</a>, {JUDGMENT['date']}, paras {html.escape(JUDGMENT['paras'])}.
Prepared by Plant Ledger for review by counsel; not legal advice.</p>
<p>Para 181 conditions for counsel to check (all must hold; this pack has checked only the first):</p>
<ol>{"".join(f"<li>{html.escape(x)}</li>" for x in PARA_181_CONDITIONS)}</ol>
<table><thead><tr><th>Block</th><th>Schedule MWh</th><th>Actual MWh</th><th>Potential MWh</th><th>Curtailed MWh</th><th>Hz</th><th>Rs</th></tr></thead><tbody>{rows}</tbody></table>
<p>Evidence file: {csv_path.name}. Source: {html.escape(data.source_note)}.</p></body></html>"""
        html_path = out / f"curtailment-{tag}.html"
        html_path.write_text(page)
        written += [csv_path, html_path]
    return written
