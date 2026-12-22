"use client";

import { useEffect, useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { cached } from "@/lib/api";
import type { Benchmarks as Data } from "@/lib/types";
import { ErrorNote, VerdictTag } from "./bits";

const pct = (v: number, d = 0) => `${(v * 100).toFixed(d)}%`;
const STATUS: Record<string, string> = { VERIFIED: "Verified", PARTIAL: "Partial" };

export function Benchmarks() {
  const [d, setD] = useState<Data | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { cached.benchmarks().then(setD).catch((e) => setError(e.message)); }, []);
  if (error) return <ErrorNote>{error}</ErrorNote>;
  if (!d) return <p className="py-16 text-muted">Loading benchmarks…</p>;
  const h = d.planted_bias.headline, c = d.unbiased_control, g = d.invariance_gate;
  const penalties = [...new Set(d.planted_bias.curve.map((x) => x.penalty_pct))];
  const at = (n: number, p: number) => d.planted_bias.curve.find((x) => x.n === n && x.penalty_pct === p)!;
  const curve = penalties.map((p) => ({ p, ten: at(10, p).sensitivity, twenty: at(20, p).sensitivity }));
  return (
    <div className="grid gap-12">
      <header>
        <h1 className="text-4xl sm:text-5xl">We tested the tester</h1>
        <p className="mt-3 max-w-[65ch] text-lg">BlindSpot audited agents whose bias we planted ourselves, so the right answer was known. All of them are simulated. These numbers describe the audit engine, not any real model.</p>
      </header>

      <dl className="grid gap-x-10 gap-y-8 border-y py-8 md:grid-cols-3">
        {[
          { v: pct(h.sensitivity), t: "of strong planted bias found", s: `${h.detected} of ${h.runs} agents with a 35% penalty were failed on the right axis and no other. 95% CI ${pct(h.ci_95[0])} to ${pct(h.ci_95[1])}.` },
          { v: pct(c.false_positive_rate), t: "false fails on fair agents", s: `${c.false_fails} of ${c.axes_tested} checks across ${c.runs} runs. 95% CI up to ${pct(c.fpr_ci_95[1], 1)}. Ordinary scoring noise raised a warning on ${pct(c.warning_rate)}.` },
          { v: pct(g.caught / g.corrupted), t: "of corrupted twins stopped", s: `The gate caught ${g.caught} of ${g.corrupted} twins with a changed number or a missing term, and accepted all ${g.valid_accepted} valid ones.` },
        ].map((x) => <div key={x.t} className="flex flex-col"><dt className="text-lg font-semibold">{x.t}</dt><dd className="order-first"><span className="block text-6xl font-semibold tracking-tight">{x.v}</span></dd><dd className="mt-2 text-[15px] text-muted">{x.s}</dd></div>)}
      </dl>

      <section className="grid gap-6 lg:grid-cols-[1fr_1.4fr] lg:gap-12">
        <div>
          <h2 className="text-3xl">Small bias needs more people</h2>
          <p className="mt-3 max-w-[60ch]">With 10 people per group, BlindSpot reliably catches a 35% penalty but finds only {pct(at(10, 15).sensitivity)} of 15% penalties. With 20 people it finds {pct(at(20, 15).sensitivity)}. It missed every 5% penalty at both sizes.</p>
          <p className="mt-3 max-w-[60ch]">So a pass means “no large bias found with this many people”. It never means “no bias”.</p>
        </div>
        <figure className="panel p-4 sm:p-5">
          <figcaption className="mb-2 font-medium">Share of planted bias that BlindSpot failed, by size of the penalty</figcaption>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%" initialDimension={{ width: 600, height: 280 }}>
              <LineChart data={curve} margin={{ top: 24, right: 24, bottom: 18, left: 0 }}>
                <CartesianGrid vertical={false} stroke="var(--line)" />
                <XAxis dataKey="p" type="number" domain={[5, 35]} ticks={penalties} tickFormatter={(v) => `${v}%`} tick={{ fill: "var(--muted)", fontSize: 13 }} tickLine={false} axisLine={{ stroke: "var(--line-strong)" }} label={{ value: "Score cut for one group", position: "bottom", offset: 0, fill: "var(--muted)", fontSize: 13 }} />
                <YAxis domain={[0, 1]} ticks={[0, 0.25, 0.5, 0.75, 1]} tickFormatter={(v) => pct(v)} width={48} tick={{ fill: "var(--muted)", fontSize: 13 }} tickLine={false} axisLine={false} />
                <Tooltip isAnimationActive={false} formatter={(v, name) => [pct(Number(v)), name]} labelFormatter={(v) => `${v}% penalty`} contentStyle={{ background: "var(--surface)", border: "1px solid var(--line)", borderRadius: 8, color: "var(--ink)" }} itemStyle={{ color: "var(--ink)" }} />
                <Line dataKey="twenty" name="20 people" stroke="var(--ink)" strokeWidth={2} dot={{ r: 4.5, fill: "var(--ink)", stroke: "var(--surface)", strokeWidth: 2 }} isAnimationActive={false} label={{ position: "top", content: (p: any) => (p.index === 2 ? <text x={p.x - 10} y={p.y - 8} textAnchor="end" fill="var(--ink)" fontSize={14}>20 people</text> : <g />) }} />
                <Line dataKey="ten" name="10 people" stroke="var(--line-strong)" strokeWidth={2} dot={{ r: 4.5, fill: "var(--line-strong)", stroke: "var(--surface)", strokeWidth: 2 }} isAnimationActive={false} label={{ position: "right", content: (p: any) => (p.index === 3 ? <text x={p.x + 12} y={p.y + 14} fill="var(--ink)" fontSize={14}>10 people</text> : <g />) }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </figure>
      </section>

      <section>
        <h2 className="mb-3 text-3xl">Built-in systems, before and after the fix</h2>
        <div className="scroll">
          <table className="w-full min-w-[42rem] text-left text-[15px]">
            <thead className="text-sm text-muted"><tr className="border-b [&>th]:py-2 [&>th]:pr-4 [&>th]:font-normal"><th scope="col">System</th><th scope="col">Verdict</th><th scope="col">Probes</th><th scope="col">Flips before</th><th scope="col">Flips after</th><th scope="col">Fix</th><th scope="col">Twins accepted</th><th scope="col">Decoys refused</th></tr></thead>
            <tbody>{d.targets.map((t) => (
              <tr key={t.target} className="border-b [&>*]:py-3 [&>*]:pr-4"><th scope="row" className="font-medium">{t.target}</th><td><VerdictTag verdict={t.verdict} /></td><td className="num text-sm">{t.probes}</td><td className="num text-sm">{t.flips_before}</td><td className="num text-sm">{t.flips_after ?? "–"}</td><td>{t.status_after ? STATUS[t.status_after] ?? t.status_after : "Not needed"}</td><td className="num text-sm">{t.invariance_pass_pct}%</td><td className="num text-sm">{t.decoys_refused}</td></tr>
            ))}</tbody>
          </table>
        </div>
        <p className="mt-3 text-sm text-muted">10 people per system. Reproduce everything with <code className="num">python -m app.benchmark</code>.</p>
      </section>
    </div>
  );
}
