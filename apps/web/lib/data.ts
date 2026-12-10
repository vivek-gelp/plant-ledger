// Reads Plant Ledger results. Two sources, same shapes:
// - Supabase (deployed): NEXT_PUBLIC_SUPABASE_URL + NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY. The key is
//   public by design; row-level security decides what it can read (only the demo customer, when
//   nobody is signed in).
// - Fixture (tests, or no Supabase settings): fixtures/sample.json, the same rows publish-ledger writes.
import { createClient } from "@supabase/supabase-js";
import fixture from "../fixtures/sample.json";

export type Plant = { plant_id: string; name: string; capacity_ac_mw: number; connection: string;
  state_code: string; source: string; as_of: string; ledger_as_of?: string | null };
export type Day = { date: string; expected_mwh: number; actual_mwh: number; revenue_inr: number;
  loss_soiling_inr: number; loss_fault_inr: number; loss_outage_inr: number; loss_curtailment_inr: number;
  loss_unexplained_inr: number; dsm_penalty_inr: number; dsm_forecast_inr: number; dsm_curtailment_inr: number;
  dsm_plant_inr: number; dsm_rule: string; data_gap_blocks: number | null };
export type Repair = { scb_id: string; loss_pct: number; likely_fault: string; since: string; inr_per_day: number; as_of: string };
export type Wash = { inverter_id: string; soiling_pct: number; net_benefit_inr: number; action: string; wash_on: string | null; as_of: string };
export type Claim = { start_ts: string; end_ts: string; instructed_mw: number; lost_mwh: number; issued_by: string;
  reason: string; review_value_inr: number; verdict: string; lost_energy_method: string };
export type Recon = { week_start: string; ours_inr: number; official_inr: number; difference_inr: number; flag: boolean };
export type Run = { as_of: string; log: Record<string, unknown> };
export type Ledger = { plant: Plant; days: Day[]; repairs: Repair[]; washes: Wash[]; claims: Claim[]; recon: Recon[]; run: Run | null };

const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
const key = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;
export const dataSource = url && key && process.env.PL_DATA !== "fixture" ? "supabase" : "fixture";

const F = fixture as unknown as { plants: Plant[]; ledger_daily: (Day & { plant_id: string })[];
  repair_list: (Repair & { plant_id: string })[]; wash_plan: (Wash & { plant_id: string })[];
  curtailment_claims: (Claim & { plant_id: string })[]; dsm_reconciliation: (Recon & { plant_id: string })[];
  runs: (Run & { plant_id: string })[] };

function latest<T extends { as_of: string }>(rows: T[]): T[] {
  const last = rows.reduce((m, r) => (r.as_of > m ? r.as_of : m), "");
  return rows.filter((r) => r.as_of === last);
}

// plants.as_of is the date of the uploaded data; the list shows the latest ledger run instead,
// which is the date the numbers on the plant page are for.
function withLedgerDate(plants: Plant[], runs: { plant_id: string; as_of: string }[]): Plant[] {
  return plants.map((p) => ({ ...p, ledger_as_of: runs.filter((r) => r.plant_id === p.plant_id)
    .reduce<string | null>((m, r) => (m === null || r.as_of > m ? r.as_of : m), null) }));
}

export async function getPlants(): Promise<Plant[]> {
  if (dataSource === "fixture") return withLedgerDate(F.plants, F.runs);
  const db = createClient(url!, key!, { auth: { persistSession: false } });
  const { data, error } = await db.from("plants").select("plant_id,name,capacity_ac_mw,connection,state_code,source,as_of").order("name");
  if (error) throw new Error(`plants: ${error.message}`);
  const runs = await db.from("runs").select("plant_id,as_of");
  if (runs.error) throw new Error(`runs: ${runs.error.message}`);
  return withLedgerDate(data as Plant[], runs.data as { plant_id: string; as_of: string }[]);
}

export async function getLedger(plantId: string): Promise<Ledger | null> {
  if (dataSource === "fixture") {
    const plant = F.plants.find((p) => p.plant_id === plantId);
    if (!plant) return null;
    const mine = <T extends { plant_id: string }>(rows: T[]) => rows.filter((r) => r.plant_id === plantId);
    const runs = mine(F.runs).sort((a, b) => (a.as_of < b.as_of ? 1 : -1));
    return { plant, days: mine(F.ledger_daily).sort((a, b) => (a.date < b.date ? -1 : 1)),
      repairs: latest(mine(F.repair_list)), washes: latest(mine(F.wash_plan)),
      claims: mine(F.curtailment_claims), recon: mine(F.dsm_reconciliation), run: runs[0] ?? null };
  }
  const db = createClient(url!, key!, { auth: { persistSession: false } });
  const one = async <T,>(q: PromiseLike<{ data: T | null; error: { message: string } | null }>, what: string): Promise<T> => {
    const { data, error } = await q;
    if (error) throw new Error(`${what}: ${error.message}`);
    return data as T;
  };
  const plants = await one<Plant[]>(db.from("plants").select("plant_id,name,capacity_ac_mw,connection,state_code,source,as_of").eq("plant_id", plantId), "plant");
  if (!plants.length) return null;
  const [days, repairs, washes, claims, recon, runs] = await Promise.all([
    one<Day[]>(db.from("ledger_daily").select("*").eq("plant_id", plantId).order("date"), "ledger"),
    one<Repair[]>(db.from("repair_list").select("*").eq("plant_id", plantId), "repair list"),
    one<Wash[]>(db.from("wash_plan").select("*").eq("plant_id", plantId), "wash plan"),
    one<Claim[]>(db.from("curtailment_claims").select("*").eq("plant_id", plantId).order("start_ts"), "curtailment"),
    one<Recon[]>(db.from("dsm_reconciliation").select("*").eq("plant_id", plantId).order("week_start"), "DSM weeks"),
    one<Run[]>(db.from("runs").select("as_of,log").eq("plant_id", plantId).order("as_of", { ascending: false }).limit(1), "runs"),
  ]);
  return { plant: plants[0], days, repairs: latest(repairs), washes: latest(washes), claims, recon, run: runs[0] ?? null };
}

export function inr(v: number | null | undefined): string {
  if (v == null || Number.isNaN(v)) return "–";
  const a = Math.abs(v), s = v < 0 ? "−" : "";
  if (a >= 1e7) return `${s}₹${(a / 1e7).toFixed(2)} cr`;
  if (a >= 1e5) return `${s}₹${(a / 1e5).toFixed(2)} lakh`;
  return `${s}₹${Math.round(a).toLocaleString("en-IN")}`;
}
