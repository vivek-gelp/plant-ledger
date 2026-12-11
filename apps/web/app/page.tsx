import Link from "next/link";
import { dataSource, getPlants } from "@/lib/data";

export const dynamic = "force-dynamic";

export default async function Home() {
  const plants = await getPlants();
  return (<>
    <p className="muted">Plant Ledger</p>
    <h1>Plants</h1>
    <p className="muted">Each plant&apos;s morning ledger: rupees lost yesterday, split by cause, with the repair list, wash plan,
      curtailments worth reviewing and DSM weeks to query.</p>
    <table><thead><tr><th>Plant</th><th className="num">AC MW</th><th>Connection</th><th>State</th><th>Ledger as of</th></tr></thead>
      <tbody>{plants.map((p) => (<tr key={p.plant_id}>
        <td><Link href={`/plants/${encodeURIComponent(p.plant_id)}`}>{p.name}</Link></td>
        <td className="num">{p.capacity_ac_mw}</td><td>{p.connection?.toUpperCase()}</td><td>{p.state_code}</td><td>{p.ledger_as_of ?? "no run yet"}</td></tr>))}
      </tbody></table>
    {plants.length === 0 && <p>No plants you can see. Sign-in for customers comes in a later milestone.</p>}
    <p className="note">Data source: {dataSource === "supabase" ? "Plant Ledger database (Mumbai)" : "bundled sample file"}.
      The only public plant is a synthetic sample with injected problems; nothing here is a real plant.</p>
  </>);
}
