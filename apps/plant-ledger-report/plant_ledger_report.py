"""Morning ledger as one static HTML page. Public entry of apps/plant-ledger-report.

render(ctx) -> str. `ctx` is the dict the daily job builds (see services/jobs/plant-daily).
This is the version-1 screen: emailed or opened as a file. The Next.js web app reads the
same outputs from the database in a later milestone.
"""
from __future__ import annotations

import html

import pandas as pd

CAUSES = [  # (column, label, css var) in fixed categorical order
    ("dsm_penalty_inr", "DSM penalty", "--series-1"),
    ("loss_soiling_inr", "Soiling", "--series-2"),
    ("loss_fault_outage_inr", "Faults and outages", "--series-3"),
    ("loss_curtailment_inr", "Curtailment", "--series-4"),
    ("loss_unexplained_inr", "Unexplained", "--series-5"),
]


def inr(x: float) -> str:
    """Indian format: Rs 1.2 lakh / Rs 3.4 crore / Rs 9,500."""
    x = float(x)
    if abs(x) >= 1e7:
        return f"₹{x / 1e7:.2f} crore"
    if abs(x) >= 1e5:
        return f"₹{x / 1e5:.2f} lakh"
    return f"₹{x:,.0f}"


def _table(df: pd.DataFrame, cols: dict, empty: str) -> str:
    if df is None or len(df) == 0:
        return f"<p class='muted'>{html.escape(empty)}</p>"
    head = "".join(f"<th>{html.escape(v)}</th>" for v in cols.values())
    body = ""
    for _, r in df.iterrows():
        cells = ""
        for k in cols:
            v = r[k]
            if isinstance(v, float) and "inr" in k:
                v = inr(v)
            elif isinstance(v, float):
                v = f"{v:,.2f}"
            elif isinstance(v, pd.Timestamp):
                v = v.strftime("%d %b %H:%M")
            cells += f"<td>{html.escape(str(v))}</td>"
        body += f"<tr>{cells}</tr>"
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def _chart(days: pd.DataFrame) -> str:
    """Stacked daily bars of rupees lost by cause, SVG, with per-segment hover titles."""
    d = days.copy()
    d["loss_fault_outage_inr"] = d["loss_fault_inr"] + d["loss_outage_inr"]
    d["loss_unexplained_inr"] = d["loss_unexplained_inr"].clip(lower=0)
    W, H, L, B, T = 720, 260, 56, 28, 12
    n = len(d)
    bw = (W - L - 8) / max(n, 1)
    top = max(float(sum(d[c].clip(lower=0) for c, _, _ in CAUSES).max()), 1.0)
    step = 10 ** (len(str(int(top))) - 1)
    for m in (1, 2, 2.5, 5, 10):
        if top / (step * m) <= 5:
            step = step * m
            break
    ymax = step * (int(top // step) + 1)
    y = lambda v: T + (H - T - B) * (1 - v / ymax)  # noqa: E731
    grid = ""
    v = 0.0
    while v <= ymax + 1e-9:
        grid += (f"<line x1='{L}' x2='{W - 8}' y1='{y(v):.1f}' y2='{y(v):.1f}' class='grid'/>"
                 f"<text x='{L - 6}' y='{y(v) + 4:.1f}' text-anchor='end' class='tick'>{inr(v).replace('₹', '')}</text>")
        v += step
    bars = ""
    for i, (day, r) in enumerate(d.iterrows()):
        x = L + i * bw + 1
        base = 0.0
        label = pd.Timestamp(day).strftime("%d %b")
        for c, name, var in CAUSES:
            val = max(float(r[c]), 0.0)
            if val <= 0:
                continue
            y0, y1 = y(base), y(base + val)
            hgt = max(y0 - y1 - 1, 0.5)  # 1px surface gap between segments
            bars += (f"<rect x='{x:.1f}' y='{y1:.1f}' width='{max(bw - 2, 1):.1f}' height='{hgt:.1f}' "
                     f"style='fill:var({var})'><title>{label}: {name} {inr(val)}</title></rect>")
            base += val
    ticks = ""
    for i, day in enumerate(d.index):
        if i % 7 == 0:
            ticks += f"<text x='{L + i * bw + bw / 2:.1f}' y='{H - 8}' text-anchor='middle' class='tick'>{pd.Timestamp(day).strftime('%d %b')}</text>"
    legend = "".join(f"<span class='key'><i style='background:var({var})'></i>{name}</span>" for _, name, var in CAUSES)
    return (f"<div class='legend'>{legend}</div><svg viewBox='0 0 {W} {H}' role='img' "
            f"aria-label='Rupees lost per day by cause'>{grid}{bars}{ticks}"
            f"<line x1='{L}' x2='{W - 8}' y1='{y(0):.1f}' y2='{y(0):.1f}' class='axis'/></svg>")


STYLE = """
.viz-root{color-scheme:light;--surface-1:#fff;--text-primary:#191919;--text-secondary:#666;--grid:#e6e6e6;
--series-1:#257de0;--series-2:#f47230;--series-3:#00b894;--series-4:#f2a600;--series-5:#ee7fac;--flag:#c62828}
@media (prefers-color-scheme:dark){:root:where(:not([data-theme="light"])) .viz-root{color-scheme:dark;--surface-1:#191919;
--text-primary:#efefef;--text-secondary:#9c9c9c;--grid:#333;--series-1:#338ced;--series-2:#e76624;--series-3:#00a888;
--series-4:#d28e05;--series-5:#e24d8b;--flag:#ef5350}}
body{margin:0;background:var(--surface-1);color:var(--text-primary);font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}
main{max-width:860px;margin:0 auto;padding:24px 20px 64px}
h1{font-size:22px;margin:0 0 4px}h2{font-size:17px;margin:32px 0 8px}
.muted,.note{color:var(--text-secondary);font-size:13px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin:16px 0}
.tile{border:1px solid var(--grid);border-radius:10px;padding:12px 14px}.tile b{display:block;font-size:24px}
.tile span{color:var(--text-secondary);font-size:13px}
table{border-collapse:collapse;width:100%;font-size:13px}th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--grid)}
th{color:var(--text-secondary);font-weight:600}
svg{width:100%;height:auto}.grid{stroke:var(--grid)}.axis{stroke:var(--text-secondary)}
.tick{fill:var(--text-secondary);font-size:11px}.legend{display:flex;flex-wrap:wrap;gap:14px;font-size:13px;margin:4px 0}
.key i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px;vertical-align:middle}
.flag{color:var(--flag);font-weight:600}
"""


def render(ctx: dict) -> str:
    p, days, as_of = ctx["plant"], ctx["days"], ctx["as_of"]
    y = days.iloc[-1]
    ydate = pd.Timestamp(days.index[-1]).strftime("%A %d %B %Y")
    mtd = days[days.index.month == days.index[-1].month]
    lost_y = y["loss_total_inr"] + y["dsm_penalty_inr"]
    lost_mtd = mtd["loss_total_inr"].sum() + mtd["dsm_penalty_inr"].sum()
    split_y = [("DSM penalty", y["dsm_penalty_inr"]), ("Soiling", y["loss_soiling_inr"]),
               ("Faults", y["loss_fault_inr"]), ("Inverter outages", y["loss_outage_inr"]),
               ("Curtailment", y["loss_curtailment_inr"]), ("Unexplained", y["loss_unexplained_inr"])]
    split_rows = "".join(f"<tr><td>{n}</td><td>{inr(v)}</td><td>{inr(m)}</td></tr>" for (n, v), m in zip(
        split_y, [mtd["dsm_penalty_inr"].sum(), mtd["loss_soiling_inr"].sum(), mtd["loss_fault_inr"].sum(),
                  mtd["loss_outage_inr"].sum(), mtd["loss_curtailment_inr"].sum(), mtd["loss_unexplained_inr"].sum()]))
    dsm_rows = "".join(f"<tr><td>{n}</td><td>{inr(y[c])}</td><td>{inr(mtd[c].sum())}</td></tr>" for n, c in [
        ("Forecast error (QCA schedule)", "dsm_forecast_inr"), ("Curtailment not revised in schedule", "dsm_curtailment_inr"),
        ("Plant losses (soiling, faults, outages)", "dsm_plant_inr")])
    a = ctx["audit_summary"]
    warn = "".join(f"<li>{html.escape(w)}</li>" for w in ctx.get("warnings", []))
    gaps = int(y.get("data_gap_blocks", 0))
    gap_note = (f'<p class="muted">{gaps} of yesterday\'s sunny blocks had no reading for at least one inverter. '
                'Losses in those blocks are counted from the meter and shown as unexplained, not as an outage.</p>') if gaps else ""
    rule_note = ", ".join(f"{k} ({v})" for k, v in ctx["rule_status"].items())
    flags, plan, washes, claims, recon = ctx["flags"], ctx["plan"], ctx["washes"], ctx["claims"], ctx["recon"]
    bad_washes = washes[washes["verified"] == False] if len(washes) else washes  # noqa: E712
    recon_flagged = recon[recon["flag"]].reset_index() if recon is not None else None
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Plant Ledger: {html.escape(p['name'])}, {ydate}</title><style>{STYLE}</style></head>
<body class="viz-root"><main>
<p class="muted">Plant Ledger · {html.escape(p['name'])} · {p['capacity_ac_mw']:.0f} MW AC · {p['connection'].upper()} · {p['state_code']}</p>
<h1>{ydate}: the plant lost {inr(lost_y)}</h1>
<p class="muted">{inr(lost_mtd)} so far this month, {100 * lost_mtd / max(mtd['revenue_inr'].sum(), 1):.1f}% of revenue. Data: {html.escape(ctx['source_note'])}.</p>
{gap_note}
<div class="tiles">
<div class="tile"><span>Energy lost yesterday</span><b>{y['loss_total_mwh']:.1f} MWh</b><span>{inr(y['loss_total_inr'])} at the PPA rate</span></div>
<div class="tile"><span>DSM penalty yesterday</span><b>{inr(y['dsm_penalty_inr'])}</b><span>rule {html.escape(str(y['dsm_rule']))}</span></div>
<div class="tile"><span>Curtailment worth reviewing, period</span><b>{inr(a['curtailment_review_inr'])}</b><span>{a['curtailment_events']} instructions checked</span></div>
<div class="tile"><span>DSM account weeks to query</span><b>{a['dsm_weeks_flagged']} of {a['dsm_weeks_checked']}</b><span>{inr(a['dsm_overcharged_inr'])} overcharged</span></div>
</div>

<h2>Where yesterday's money went</h2>
<table><thead><tr><th>Cause</th><th>Yesterday</th><th>Month to date</th></tr></thead><tbody>{split_rows}</tbody></table>

<h2>DSM penalty by cause</h2>
<table><thead><tr><th>Cause</th><th>Yesterday</th><th>Month to date</th></tr></thead><tbody>{dsm_rows}</tbody></table>
<p class="note">Split by recomputing the charge with each loss added back: forecast error first, then curtailment, then plant losses.</p>

<h2>Rupees lost per day, last {len(days)} days</h2>
{_chart(days)}

<h2>Fix today: strings and SCBs ranked by rupees</h2>
{_table(flags, {"scb_id": "SCB", "loss_pct": "Below peers %", "likely_fault": "Likely fault", "since": "Since", "inr_per_day": "₹ per day"}, "No SCB below its peers this week.")}
<p class="note">Confirm each with a thermal camera walk before repair; output is re-checked against peers after the fix.</p>

<h2>Wash plan, next 7 days</h2>
{_table(plan[plan['action'] == 'wash'] if len(plan) else plan, {"inverter_id": "Block (inverter)", "soiling_pct": "Dust now %", "loss_inr_per_day": "₹ lost per day", "net_benefit_inr": "Net benefit of washing", "wash_on": "Wash on"}, "No wash pays before the next useful rain.")}
<p class="note">{html.escape(ctx['plan_note'])}</p>

<h2>Washes billed but not seen</h2>
{_table(bad_washes, {"date": "Date", "inverter_id": "Block", "soiling_before_pct": "Dust before %", "recovery_pct": "Recovery seen %", "note": "What to do"}, "Every logged wash this period shows its recovery.")}

<h2>Curtailment claims</h2>
{_table(claims, {"start": "Start", "instructed_mw": "Cap MW", "lost_mwh": "Lost MWh", "freq_max_hz": "Max Hz", "issued_by": "Issued by", "reason": "Stated reason", "review_value_inr": "At stake", "verdict": "Verdict"}, "No curtailment instructions logged.")}
<p class="note">Worth reviewing means frequency stayed in the 49.90 to 50.05 Hz band and the instruction stated no grid-security reason. That alone does not show the curtailment was commercial: line loading and voltage are not checked. Law to review: Must-Run Rules 2021, rule 3; <a href="https://aptel.gov.in/sites/default/files/2025-09/Judgement%20in%20Appeal%20No.%20108%20of%202018.pdf">APTEL Appeal No. 108 of 2018</a> (Tanot Wind, 11 Sep 2025), para 181 (five conditions; frequency is only the first), para 186 (50.05 Hz) and para 187 (compensation). Not legal advice: counsel reviews before anything is filed.</p>

<h2>DSM account weeks to query</h2>
{_table(recon_flagged, {"week_start": "Week of", "ours_inr": "Our recomputation", "official_inr": "Official account", "difference_inr": "Difference", "note": "What to do"}, "Official weekly accounts match our recomputation.")}

<h2>Notes</h2>
<ul class="note">{warn}<li>DSM rules used: {html.escape(rule_note)}. "text-checked" means checked against the notified regulation text; "account-matched" means also reproduced from an official weekly account.</li>
<li>Report generated for {html.escape(str(as_of))}. Expected output from on-site irradiance (PVWatts via pvlib).</li></ul>
</main></body></html>"""
