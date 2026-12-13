import { getLedger } from "@/lib/data";
import { csvResponse } from "@/lib/csv";

// GET /plants/{id}/download?list=repairs|washes : the list as shown on the plant page, as CSV.
export async function GET(req: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const L = await getLedger(decodeURIComponent(id));
  if (!L) return new Response("Not found", { status: 404 });
  const list = new URL(req.url).searchParams.get("list");
  const asOf = L.run?.as_of ?? L.plant.as_of;
  if (list === "repairs")
    return csvResponse(`${L.plant.plant_id}-repairs-${asOf}.csv`, ["string_box", "output_lost_pct", "likely_fault", "since", "inr_per_day"],
      L.repairs.map((r) => [r.scb_id, r.loss_pct, r.likely_fault, r.since, Math.round(r.inr_per_day)]));
  if (list === "washes")
    return csvResponse(`${L.plant.plant_id}-wash-plan-${asOf}.csv`, ["inverter", "dust_pct", "net_benefit_inr", "wash_on"],
      L.washes.filter((w) => w.action === "wash").map((w) => [w.inverter_id, w.soiling_pct, Math.round(w.net_benefit_inr), w.wash_on]));
  return new Response("Unknown list. Use ?list=repairs or ?list=washes.", { status: 400 });
}
