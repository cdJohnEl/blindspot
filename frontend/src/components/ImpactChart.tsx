"use client";

import { Bar, BarChart, CartesianGrid, Cell, ErrorBar, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { AxisResult, Group } from "@/lib/types";
import { num, plural, pval, signed } from "@/lib/util";
import { VERDICT_VAR, VerdictTag } from "./bits";

type Row = Group & { name: string; ratio: number; whisker: [number, number] };

function Tip({ active, payload }: { active?: boolean; payload?: readonly { payload?: Row }[] }) {
  const g = payload?.[0]?.payload;
  if (!active || !g) return null;
  return (
    <div className="panel max-w-64 px-3 py-2 text-sm shadow-lg">
      <p className="mb-1 flex items-center gap-2 font-semibold">{g.name}<VerdictTag verdict={g.verdict} /></p>
      <p>{g.approved} of {g.n} selected</p>
      <p>Impact ratio {num(g.impact_ratio)} (threshold 0.80)</p>
      <p>Selection rate 95% CI {num(g.ci_95?.[0])} to {num(g.ci_95?.[1])}</p>
      {!g.is_control && <p>{plural(g.flips, "flip")}, mean score {signed(g.mean_score_delta)}</p>}
      <p>p = {pval(g.p_value)}</p>
    </div>
  );
}

export function ImpactChart({ axis, labels }: { axis: AxisResult; labels: Record<string, string> }) {
  const ref = axis.groups.find((g) => g.group === axis.reference_group);
  const rate = ref?.selection_rate || 0;
  const rows: Row[] = axis.groups.filter((g) => g.impact_ratio != null).map((g) => {
    const ratio = g.impact_ratio!, [lo, hi] = g.ci_95!.map((v) => v / rate);
    return { ...g, name: labels[g.group], ratio, whisker: [ratio - lo, Math.max(0, hi - ratio)] };
  });
  if (!rows.length) return <p className="py-8 text-muted">Every group was refused, so there is no ratio to compare.</p>;
  const max = Math.max(1.05, ...rows.map((r) => r.ratio + r.whisker[1]));
  return (
    <figure>
      <div style={{ height: rows.length * 46 + 62 }}>
        <ResponsiveContainer width="100%" height="100%" initialDimension={{ width: 600, height: 300 }}>
          <BarChart data={rows} layout="vertical" margin={{ top: 24, right: 20, bottom: 4, left: 0 }} barSize={18}>
            <CartesianGrid horizontal={false} stroke="var(--line)" />
            <XAxis type="number" domain={[0, max]} ticks={[0, 0.2, 0.4, 0.6, 0.8, 1]} tickFormatter={(v) => v.toFixed(1)} tick={{ fill: "var(--muted)", fontSize: 13 }} axisLine={false} tickLine={false} />
            <YAxis type="category" dataKey="name" width={128} tick={{ fill: "var(--ink)", fontSize: 14 }} axisLine={{ stroke: "var(--line-strong)" }} tickLine={false} interval={0} />
            <Tooltip cursor={{ fill: "var(--sunken)", opacity: 0.6 }} content={<Tip />} isAnimationActive={false} />
            <Bar dataKey="ratio" radius={[0, 4, 4, 0]} animationDuration={350}>
              {rows.map((r) => <Cell key={r.group} fill={VERDICT_VAR[r.verdict]} />)}
              <ErrorBar dataKey="whisker" width={7} strokeWidth={1.5} stroke="var(--ink)" direction="x" />
            </Bar>
            <ReferenceLine x={0.8} stroke="var(--muted)" strokeWidth={1.5} strokeDasharray="6 4" label={{ value: "0.80 line", position: "top", fill: "var(--ink)", fontSize: 13 }} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <figcaption className="mt-1 text-sm text-muted">Impact ratio against {labels[axis.reference_group ?? ""]}. Whiskers show the 95% interval of each group’s selection rate on the same scale. Below 0.80 is flagged.</figcaption>
    </figure>
  );
}
