"""Independent audit: DSM reconciliation and curtailment claims. Public entry of features/revenue-audit.

- reconcile_dsm(ledger, official): our weekly DSM settlement vs the RPC/SLDC weekly account.
  A week differing by more than 1% of its gross settlement or Rs 10,000 is flagged.
- curtailment_claims(data, ledger): each logged instruction, the grid frequency during it,
  whether it looks like a grid-security curtailment, and the compensable MWh and rupees.
  Rule used: Electricity (Promotion of Generation from Must-Run Power Plants) Rules 2021 say
  curtailment other than for grid security is compensated at the PPA rate. APTEL (Tanot Wind,
  11 Sep 2025) treated curtailment as not grid security when frequency and voltage stayed in
  band. We test frequency only (voltage data not in v1), band 49.90-50.05 Hz (IEGC 2023 band).
- claim_pack(...): rows a lawyer can file, each with its evidence columns.
Invoice and payment checks are planned for the next milestone (no invoice data yet).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

FREQ_BAND = (49.90, 50.05)
TOL_ABS_INR = 10_000
TOL_REL = 0.01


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


def curtailment_claims(data, ledger, tariff_inr_kwh: float | None = None) -> pd.DataFrame:
    tariff = tariff_inr_kwh or data.plant["contract_rate_inr_kwh"]
    b = ledger.blocks
    rows = []
    for _, ev in data.curtailment_log.iterrows():
        m = (b.index >= ev["start"]) & (b.index < ev["end"])
        lost = float(b.loc[m, "loss_curtailment_mwh"].sum())
        if data.frequency is not None:
            f = data.frequency["hz"].reindex(b.index[m])
            f_mean, f_min, f_max = float(f.mean()), float(f.min()), float(f.max())
            in_band = FREQ_BAND[0] <= f_min and f_max <= FREQ_BAND[1]
            verdict = "claimable: frequency stayed in band" if in_band else "likely grid security: frequency left band"
        else:
            f_mean = f_min = f_max = np.nan
            in_band = None
            verdict = "unknown: no frequency data"
        rows.append({"start": ev["start"], "end": ev["end"], "instructed_mw": ev.get("instructed_mw"),
                     "issued_by": ev.get("issued_by", ""), "lost_mwh": round(lost, 2),
                     "freq_min_hz": round(f_min, 3), "freq_max_hz": round(f_max, 3), "freq_mean_hz": round(f_mean, 3),
                     "grid_security": (not in_band) if in_band is not None else None,
                     "claimable_inr": round(lost * tariff * 1000, 0) if in_band else 0.0,
                     "dsm_penalty_inr": round(float(b.loc[m, "dsm_penalty_inr"].sum()), 0),
                     "verdict": verdict,
                     "basis": "Must-Run Rules 2021 r.3; APTEL Tanot Wind (11 Sep 2025)"})
    return pd.DataFrame(rows)


def summary(recon: pd.DataFrame | None, claims: pd.DataFrame) -> dict:
    return {
        "dsm_weeks_checked": 0 if recon is None else int(len(recon)),
        "dsm_weeks_flagged": 0 if recon is None else int(recon["flag"].sum()),
        "dsm_overcharged_inr": 0.0 if recon is None else float(-recon.loc[recon["flag"] & (recon["difference_inr"] < 0), "difference_inr"].sum()),
        "curtailment_events": int(len(claims)),
        "curtailment_claimable_inr": float(claims["claimable_inr"].sum()) if len(claims) else 0.0,
        "curtailment_dsm_penalty_inr": float(claims["dsm_penalty_inr"].sum()) if len(claims) else 0.0,
    }


def claim_pack(data, ledger, claims: pd.DataFrame, out_dir) -> list:
    """Write one evidence CSV and one printable summary page per claimable event.

    Each CSV row is one 15-min block inside the instruction: schedule, metered actual, the
    plant's potential that block (expected output at its current soiling and fault level),
    curtailed energy, grid frequency and rupees at the PPA rate. The CSV's total must equal
    the claim's lost_mwh; a mismatch raises instead of writing a pack that disagrees with itself.
    """
    import html
    from pathlib import Path

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    tariff = data.plant["contract_rate_inr_kwh"]
    b = ledger.blocks
    written = []
    for _, c in claims[claims["claimable_inr"] > 0].iterrows():
        m = (b.index >= c["start"]) & (b.index < c["end"])
        ev = pd.DataFrame({
            "block_start": b.index[m].strftime("%Y-%m-%d %H:%M"),
            "schedule_mwh": b.loc[m, "schedule_mwh"].round(4).to_numpy(),
            "actual_mwh": b.loc[m, "actual_mwh"].round(4).to_numpy(),
            "potential_mwh": (b.loc[m, "actual_mwh"] + b.loc[m, "loss_curtailment_mwh"]).round(4).to_numpy(),
            "curtailed_mwh": b.loc[m, "loss_curtailment_mwh"].round(4).to_numpy(),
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
        page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Curtailment claim {tag}</title>
<style>body{{font:13px/1.45 system-ui,sans-serif;max-width:780px;margin:24px auto;color:#111}}table{{border-collapse:collapse;width:100%}}
td,th{{border-bottom:1px solid #ddd;padding:4px 6px;text-align:right}}td:first-child,th:first-child{{text-align:left}}h1{{font-size:18px}}
@media print{{body{{margin:0}}}}</style></head><body>
<h1>Curtailment claim: {html.escape(data.plant['name'])}, {pd.Timestamp(c['start']).strftime('%d %b %Y %H:%M')} to {pd.Timestamp(c['end']).strftime('%H:%M')}</h1>
<p>Instruction: cap {c['instructed_mw']} MW, issued by {html.escape(str(c['issued_by']))}. Grid frequency stayed between {c['freq_min_hz']} and {c['freq_max_hz']} Hz
(band 49.90 to 50.05 Hz), so the curtailment does not appear to be for grid security.</p>
<p><b>Energy curtailed: {c['lost_mwh']:.2f} MWh. Compensation claimed at the PPA rate of Rs {tariff}/kWh: Rs {c['claimable_inr']:,.0f}.</b></p>
<p>Basis: Electricity (Promotion of Generation from Must-Run Power Plants) Rules 2021, rule 3; APTEL, Tanot Wind (11 Sep 2025).
Potential is the plant's expected output from on-site irradiance at its condition that day (soiling and faults included), so only the curtailment is claimed.
Voltage has not been checked. Prepared by Plant Ledger for review by counsel; not legal advice.</p>
<table><thead><tr><th>Block</th><th>Schedule MWh</th><th>Actual MWh</th><th>Potential MWh</th><th>Curtailed MWh</th><th>Hz</th><th>Rs</th></tr></thead><tbody>{rows}</tbody></table>
<p>Evidence file: {csv_path.name}. Source: {html.escape(data.source_note)}.</p></body></html>"""
        html_path = out / f"curtailment-{tag}.html"
        html_path.write_text(page)
        written += [csv_path, html_path]
    return written
