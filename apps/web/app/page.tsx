import Link from "next/link";
import { dataSource, getAudits, getPlants, inrExact } from "@/lib/data";

export const dynamic = "force-dynamic";

export default async function Home() {
  const [plants, audits] = await Promise.all([getPlants(), getAudits()]);
  return (<>
    <p className="muted">Plant Ledger</p>
    <h1>Plants</h1>
    <p className="muted">Each plant&apos;s morning ledger: rupees lost yesterday, split by cause, with the repair list, wash plan,
      curtailments worth reviewing and DSM weeks to query.</p>
    <table tabIndex={0} aria-label="Plants"><thead><tr><th>Plant</th><th className="num">AC MW</th><th>Connection</th><th>State</th><th>Ledger as of</th></tr></thead>
      <tbody>{plants.map((p) => (<tr key={p.plant_id}>
        <td><Link href={`/plants/${encodeURIComponent(p.plant_id)}`}>{p.name}</Link></td>
        <td className="num">{p.capacity_ac_mw}</td><td>{p.connection?.toUpperCase()}</td><td>{p.state_code}</td><td>{p.ledger_as_of ?? "no run yet"}</td></tr>))}
      </tbody></table>
    {plants.length === 0 && <p>No plants you can see. Sign-in for customers comes in a later milestone.</p>}
    <h2>Public DSM audits</h2>
    <p className="muted">Our recomputation of a generator&apos;s deviation charges beside the regional power committee&apos;s
      published weekly account, block by block. Built from public accounts only.</p>
    <table tabIndex={0} aria-label="Public DSM audits"><thead><tr><th>Generator</th><th>Account</th><th>Week</th><th className="num">Official net</th><th className="num">Ours</th><th className="num">Largest block gap</th></tr></thead>
      <tbody>{audits.map((a) => (<tr key={a.audit_id}>
        <td><Link href={`/audits/${encodeURIComponent(a.audit_id)}`}>{a.entity}</Link></td><td>{a.rpc}</td>
        <td className="date">{a.period_start} to {a.period_end}</td><td className="num">{inrExact(a.account_net_inr)}</td>
        <td className="num">{inrExact(a.engine_net_inr)}</td><td className="num">₹{a.max_block_gap_inr.toFixed(3)}</td></tr>))}
      </tbody></table>
    <p className="note">Data source: {dataSource === "supabase" ? "Plant Ledger database (Mumbai)" : "bundled sample file"}.
      The only plant listed is a synthetic sample with injected problems. Public DSM audits use real generators&apos; published accounts only.</p>
  </>);
}
