import { inr, type Day } from "@/lib/data";

// Daily rupees lost, stacked by cause. Fixed series order and colours (same as the morning report).
const SERIES: [string, (d: Day) => number, string][] = [
  ["DSM penalty", (d) => d.dsm_penalty_inr, "var(--series-1)"],
  ["Soiling", (d) => d.loss_soiling_inr, "var(--series-2)"],
  ["Faults and outages", (d) => d.loss_fault_inr + d.loss_outage_inr, "var(--series-3)"],
  ["Curtailment", (d) => d.loss_curtailment_inr, "var(--series-4)"],
  ["Unexplained", (d) => Math.max(d.loss_unexplained_inr, 0), "var(--series-5)"],
];

export default function LossChart({ days }: { days: Day[] }) {
  const W = 960, H = 280, L = 64, B = 24, T = 8;
  const totals = days.map((d) => SERIES.reduce((s, [, f]) => s + Math.max(f(d), 0), 0));
  const max = Math.max(1, ...totals);
  const step = [1e4, 2.5e4, 5e4, 1e5, 2.5e5, 5e5, 1e6].find((s) => max / s <= 5) ?? 1e6;
  const top = Math.ceil(max / step) * step;
  const y = (v: number) => T + (H - T - B) * (1 - v / top);
  const bw = (W - L) / days.length;
  const ticks = Array.from({ length: Math.round(top / step) + 1 }, (_, i) => i * step);
  return (<figure style={{ margin: 0 }}>
    <div className="legend">{SERIES.map(([n, , c]) => <span key={n}><i style={{ background: c }} />{n}</span>)}</div>
    <div className="chart-scroll" tabIndex={0} role="region" aria-label="Chart of rupees lost per day; scroll sideways on small screens"><svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Rupees lost per day by cause">
      {ticks.map((t) => (<g key={t}><line className="grid" x1={L} x2={W} y1={y(t)} y2={y(t)} />
        <text className="tick" x={L - 6} y={y(t) + 4} textAnchor="end">{inr(t)}</text></g>))}
      {days.map((d, i) => {
        let acc = 0;
        const x = L + i * bw + 1, w = Math.max(bw - 2, 1);
        return (<g key={d.date}><title>{`${d.date}: ${inr(totals[i])} lost\n` + SERIES.map(([n, f]) => `${n}: ${inr(f(d))}`).join("\n")}</title>
          <rect x={L + i * bw} y={T} width={bw} height={H - T - B} fill="transparent" />
          {SERIES.map(([n, f, c]) => {
            const v = Math.max(f(d), 0);
            if (v <= 0) return null;
            const y1 = y(acc + v), h = y(acc) - y1;
            acc += v;
            return <rect key={n} x={x} y={y1} width={w} height={Math.max(h - (h > 3 ? 1 : 0), 0.5)} fill={c} rx={1} />;
          })}
          {i % 7 === 0 && <text className="tick" x={x + w / 2} y={H - 6} textAnchor="middle">{d.date.slice(5)}</text>}
        </g>);
      })}
    </svg></div>
    <figcaption className="note">Point at a day for its split, or open the table view below. Losses are valued at the PPA rate; DSM penalty is the loss against a perfect schedule.</figcaption>
  </figure>);
}
