import Link from "next/link";
import { notFound } from "next/navigation";
import { getAudit, inrExact } from "@/lib/data";

export const dynamic = "force-dynamic";

// One public DSM audit: the published weekly account beside our block-by-block recomputation.
export default async function AuditPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const r = await getAudit(decodeURIComponent(id)); // malformed escapes are answered 404 by proxy.ts
  if (!r) notFound();
  const { audit: a, days } = r;
  const gap = (v: number) => `${v < -0.005 ? "−" : ""}₹${Math.abs(v).toFixed(2)}`;
  const matches = a.blocks_over_rs1 === 0 && Math.abs(a.engine_net_inr - a.account_net_inr) <= 2;
  const net = (v: number) => (v < 0 ? `${inrExact(-v)} paid` : `${inrExact(v)} received`);
  return (<>
    <p className="muted"><Link href="/">Plant Ledger</Link> · Public DSM audit · {a.rpc} · {a.entity}</p>
    <h1>{a.entity}, {a.period_start} to {a.period_end}: {matches ? `our recomputation matches the ${a.rpc} account` : `our recomputation differs from the ${a.rpc} account`}</h1>
    <p className="muted">{a.blocks} fifteen-minute blocks recomputed under rule {a.rule_ids.join(", ")} at the account&apos;s own
      contract rate of ₹{a.contract_rate_inr_kwh}/kWh and an AVC of {a.avc_mw} MW.</p>
    <div className="tiles">
      <div className="tile"><span>Official account, net DSM</span><b>{net(a.account_net_inr)}</b>
        <span>payable {inrExact(a.account_payable_inr)}, receivable {inrExact(a.account_receivable_inr)}</span></div>
      <div className="tile"><span>Our recomputation</span><b>{net(a.engine_net_inr)}</b>
        <span>payable {inrExact(a.engine_payable_inr)}, receivable {inrExact(a.engine_receivable_inr)}</span></div>
      <div className="tile"><span>Largest gap in any block</span><b>₹{a.max_block_gap_inr.toFixed(3)}</b>
        <span>{a.blocks_over_rs1} blocks off by more than ₹1</span></div>
      <div className="tile"><span>Over-injection above 50.05 Hz</span><b>{a.over_injection_blocks_above_50_05_hz} blocks</b>
        <span>paid in the account, as the rules allow</span></div>
    </div>
    <h2>Day by day</h2>
    <table tabIndex={0} aria-label="Day by day"><thead><tr><th>Date</th><th className="num">Official net</th><th className="num">Ours</th><th className="num">Gap</th>
      <th className="num">Deviation MWh</th><th className="num">Blocks beyond first band</th></tr></thead>
      <tbody>{days.map((d) => (<tr key={d.date}><td className="date">{d.date}</td><td className="num">{inrExact(d.account_net_inr)}</td>
        <td className="num">{inrExact(d.engine_net_inr)}</td><td className="num">{gap(d.gap_inr)}</td>
        <td className="num">{d.deviation_mwh.toFixed(3).replace("-", "−")}</td><td className="num">{d.blocks_beyond_first_band}</td></tr>))}</tbody></table>
    <p className="download"><a href={`/audits/${encodeURIComponent(a.audit_id)}/download`} download>Download day table (CSV)</a></p>
    <p className="note">Day figures are summed from the account&apos;s block-wise data file. The weekly account prints totals in lakh rupees
      rounded to the rupee, so the days can add up to a few paise more or less than the printed week.</p>
    <p className="note">Source: {a.publisher}, &ldquo;{a.source_title}&rdquo;, found at <a href={a.listing_url}>{a.listing_url}</a>,
      fetched {a.fetched_at?.slice(0, 10)}. The account&apos;s own totals were checked before use.{a.revision_note ? ` ${a.revision_note}` : ""}</p>
    <p className="note">A match is evidence, not a status change: the rule stays text-checked until a person marks it account-matched.
      Positive is money received from the pool; negative is money paid.</p>
  </>);
}
