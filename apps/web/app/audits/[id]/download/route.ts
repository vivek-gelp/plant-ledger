import { getAudit } from "@/lib/data";
import { csvResponse } from "@/lib/csv";

// GET /audits/{id}/download : the day-by-day table as CSV (+ = received from the pool, − = paid).
export async function GET(_req: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const r = await getAudit(decodeURIComponent(id));
  if (!r) return new Response("Not found", { status: 404 });
  return csvResponse(`${r.audit.audit_id}-days.csv`,
    ["date", "official_net_inr", "our_net_inr", "gap_inr", "deviation_mwh", "blocks_beyond_first_band"],
    r.days.map((d) => [d.date, d.account_net_inr, d.engine_net_inr, d.gap_inr, d.deviation_mwh, d.blocks_beyond_first_band]));
}
