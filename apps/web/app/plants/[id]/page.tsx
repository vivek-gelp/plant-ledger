import Link from "next/link";
import { notFound } from "next/navigation";
import { getLedger, inr } from "@/lib/data";
import LossChart from "./LossChart";

export const dynamic = "force-dynamic";

const lost = (d: { loss_soiling_inr: number; loss_fault_inr: number; loss_outage_inr: number; loss_curtailment_inr: number;
  loss_unexplained_inr: number; dsm_penalty_inr: number }) =>
  d.loss_soiling_inr + d.loss_fault_inr + d.loss_outage_inr + d.loss_curtailment_inr + Math.max(d.loss_unexplained_inr, 0) + d.dsm_penalty_inr;

export default async function PlantPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const L = await getLedger(decodeURIComponent(id));
  if (!L || !L.days.length) notFound();
  const { plant, days } = L;
  const y = days[days.length - 1];
  const month = y.date.slice(0, 7);
  const mtd = days.filter((d) => d.date.startsWith(month));
  const lostMtd = mtd.reduce((s, d) => s + lost(d), 0);
  const revMtd = mtd.reduce((s, d) => s + d.revenue_inr, 0);
  const shown = days.slice(-60);
  const sum = (k: keyof typeof y) => mtd.reduce((s, d) => s + (d[k] as number), 0);
  const split: [string, number, number][] = [
    ["DSM penalty", y.dsm_penalty_inr, sum("dsm_penalty_inr")], ["Soiling", y.loss_soiling_inr, sum("loss_soiling_inr")],
    ["Faults", y.loss_fault_inr, sum("loss_fault_inr")], ["Inverter outages", y.loss_outage_inr, sum("loss_outage_inr")],
    ["Curtailment", y.loss_curtailment_inr, sum("loss_curtailment_inr")],
    ["Unexplained", Math.max(y.loss_unexplained_inr, 0), mtd.reduce((s, d) => s + Math.max(d.loss_unexplained_inr, 0), 0)]];
  const washes = L.washes.filter((w) => w.action === "wash");
  const review = L.claims.filter((c) => c.review_value_inr > 0);
  const flagged = L.recon.filter((r) => r.flag);
  return (<>
    <p className="muted"><Link href="/">Plants</Link> · {plant.name} · {plant.capacity_ac_mw} MW AC · {plant.connection?.toUpperCase()} · {plant.state_code}</p>
    <h1>{y.date}: the plant lost {inr(lost(y))}</h1>
    <p className="muted">{inr(lostMtd)} so far this month, {(100 * lostMtd / Math.max(revMtd, 1)).toFixed(1)}% of revenue.
      Source: {plant.source}, as of {L.run?.as_of ?? plant.as_of}.</p>
    {(y.data_gap_blocks ?? 0) > 0 && <p className="banner">{y.data_gap_blocks} of yesterday&apos;s sunny blocks had no reading for at least one
      inverter. Losses in those blocks come from the meter and show as unexplained, not as an outage.</p>}
    <div className="tiles">
      <div className="tile"><span>Energy lost yesterday</span><b>{inr(lost(y) - y.dsm_penalty_inr)}</b><span>at the PPA rate</span></div>
      <div className="tile"><span>DSM penalty yesterday</span><b>{inr(y.dsm_penalty_inr)}</b><span>rule {y.dsm_rule}</span></div>
      <div className="tile"><span>Repairs open</span><b>{L.repairs.length}</b><span>{inr(L.repairs.reduce((s, r) => s + r.inr_per_day, 0))} a day</span></div>
      <div className="tile"><span>Curtailment worth reviewing</span><b>{inr(review.reduce((s, c) => s + c.review_value_inr, 0))}</b><span>{L.claims.length} instructions checked</span></div>
    </div>

    <h2>Where the money went, last {shown.length} days</h2>
    <LossChart days={shown} />
    <details><summary className="note">Table view</summary><div className="scroll"><table>
      <thead><tr><th>Date</th><th className="num">Lost</th><th className="num">DSM</th><th className="num">Soiling</th><th className="num">Faults</th>
        <th className="num">Outages</th><th className="num">Curtailment</th><th className="num">Unexplained</th></tr></thead>
      <tbody>{shown.slice().reverse().map((d) => (<tr key={d.date}><td>{d.date}</td><td className="num">{inr(lost(d))}</td>
        <td className="num">{inr(d.dsm_penalty_inr)}</td><td className="num">{inr(d.loss_soiling_inr)}</td><td className="num">{inr(d.loss_fault_inr)}</td>
        <td className="num">{inr(d.loss_outage_inr)}</td><td className="num">{inr(d.loss_curtailment_inr)}</td>
        <td className="num">{inr(Math.max(d.loss_unexplained_inr, 0))}</td></tr>))}</tbody></table></div></details>

    <h2>Yesterday and this month by cause</h2>
    <table><thead><tr><th>Cause</th><th className="num">Yesterday</th><th className="num">Month to date</th></tr></thead>
      <tbody>{split.map(([n, a, b]) => <tr key={n}><td>{n}</td><td className="num">{inr(a)}</td><td className="num">{inr(b)}</td></tr>)}</tbody></table>

    <h2>Repair list</h2>
    {L.repairs.length ? <table><thead><tr><th>String box</th><th className="num">Output lost</th><th>Likely fault</th><th>Since</th><th className="num">Per day</th></tr></thead>
      <tbody>{L.repairs.map((r) => <tr key={r.scb_id}><td>{r.scb_id}</td><td className="num">{r.loss_pct}%</td><td>{r.likely_fault}</td><td>{r.since}</td>
        <td className="num">{inr(r.inr_per_day)}</td></tr>)}</tbody></table> : <p>No string boxes flagged.</p>}

    <h2>Wash plan</h2>
    {washes.length ? <table><thead><tr><th>Block (inverter)</th><th className="num">Dust now</th><th className="num">Net benefit of washing</th><th>Wash on</th></tr></thead>
      <tbody>{washes.map((w) => <tr key={w.inverter_id}><td>{w.inverter_id}</td><td className="num">{w.soiling_pct}%</td>
        <td className="num">{inr(w.net_benefit_inr)}</td><td>{w.wash_on}</td></tr>)}</tbody></table> : <p>No wash pays before the next useful rain.</p>}

    <h2>Curtailment instructions</h2>
    <table><thead><tr><th>Start</th><th>Issued by</th><th>Stated reason</th><th className="num">Lost MWh</th><th className="num">At stake</th><th>Verdict</th></tr></thead>
      <tbody>{L.claims.map((c) => <tr key={c.start_ts}><td>{c.start_ts.slice(0, 16).replace("T", " ")}</td><td>{c.issued_by}</td><td>{c.reason}</td>
        <td className="num">{c.lost_mwh}</td><td className="num">{inr(c.review_value_inr)}</td><td>{c.verdict}</td></tr>)}</tbody></table>
    <p className="note">Worth reviewing means grid frequency stayed in the 49.90 to 50.05 Hz band and the instruction stated no grid-security
      reason. That alone does not show the curtailment was commercial. Law to review: Must-Run Rules 2021, rule 3; <a
      href="https://aptel.gov.in/sites/default/files/2025-09/Judgement%20in%20Appeal%20No.%20108%20of%202018.pdf">APTEL Appeal No. 108 of 2018</a>,
      paras 181 and 187. Not legal advice.</p>

    <h2>DSM weeks to query</h2>
    {flagged.length ? <table><thead><tr><th>Week from</th><th className="num">Our figure</th><th className="num">Official account</th><th className="num">Difference</th></tr></thead>
      <tbody>{flagged.map((r) => <tr key={r.week_start}><td>{r.week_start}</td><td className="num">{inr(r.ours_inr)}</td><td className="num">{inr(r.official_inr)}</td>
        <td className="num flag">{inr(r.difference_inr)}</td></tr>)}</tbody></table> : <p>Every week matches the official account within tolerance.</p>}
    <p className="note">{L.recon.length} weeks checked. Tolerance: the larger of ₹10,000 or 1% of the week&apos;s gross settlement.</p>

    <p className="banner">Synthetic sample plant with injected problems, for demonstration. No real plant data is shown.</p>
  </>);
}
