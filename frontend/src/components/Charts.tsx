import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Bin } from "../lib/api";
import { n } from "../lib/format";

const k = (v: number) => (v >= 1_000_000 ? `${(v / 1_000_000).toFixed(1)}M` : v >= 1000 ? `${Math.round(v / 1000)}K` : `${Math.round(v)}`);

export function Histogram({ bins, unit, color = "#37415C", highlight }: { bins: Bin[]; unit: string; color?: string; highlight?: number }) {
  if (!bins.length) return <p className="py-8 text-sm text-muted">No records for this selection.</p>;
  const data = bins.map((b, i) => ({ ...b, mid: (b.from + b.to) / 2, last: i === bins.length - 1 }));
  return (
    <ResponsiveContainer width="100%" height={220}>
      <BarChart data={data} margin={{ top: 8, right: 8, bottom: 4, left: 0 }} barCategoryGap={1}>
        <CartesianGrid vertical={false} stroke="#E3DDD7" />
        <XAxis dataKey="mid" tickFormatter={k} tick={{ fontSize: 11, fill: "#6B7088" }} interval="preserveStartEnd" />
        <YAxis tick={{ fontSize: 11, fill: "#6B7088" }} width={36} allowDecimals={false} />
        <Tooltip
          cursor={{ fill: "rgba(253,164,129,0.15)" }}
          content={({ active, payload }) => {
            if (!active || !payload?.length) return null;
            const b = payload[0].payload as Bin & { last: boolean };
            return (
              <div className="bg-navy px-3 py-2 text-xs text-paper">
                {n(b.from)}–{n(b.to)}
                {b.last ? "+" : ""} {unit}
                <br />
                <strong>{b.count}</strong> listings
              </div>
            );
          }}
        />
        <Bar dataKey="count" radius={0}>
          {data.map((d, i) => (
            <Cell key={i} fill={highlight != null && highlight >= d.from && highlight < d.to ? "#FDA481" : color} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

export function HBar({ rows, format }: { rows: { label: string; value: number; color?: string }[]; format: (v: number) => string }) {
  const max = Math.max(...rows.map((r) => r.value), 1);
  return (
    <ul className="space-y-2.5">
      {rows.map((r) => (
        <li key={r.label} className="grid grid-cols-[10.5rem_1fr_auto] items-center gap-3 text-sm">
          <span className="truncate text-slate">{r.label}</span>
          <span className="h-3 bg-line">
            <span className="block h-full" style={{ width: `${(r.value / max) * 100}%`, background: r.color ?? "#181A2F" }} />
          </span>
          <span className="num font-semibold">{format(r.value)}</span>
        </li>
      ))}
    </ul>
  );
}
