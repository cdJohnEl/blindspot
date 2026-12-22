"use client";

import { ArrowRight } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { gridOf } from "@/lib/api";
import type { Audit, AxisResult, Meta } from "@/lib/types";
import { AXIS_LABEL, num, pairKey, plural, pval, signed, type Pair } from "@/lib/util";
import { VerdictTag } from "./bits";
import { ImpactChart } from "./ImpactChart";
import { MatrixHeatmap } from "./MatrixHeatmap";

const RANK = { FAIL: 0, WARN: 1, ABSTAIN: 2, PASS: 3 };
const lowest = (a: AxisResult) => a.groups.reduce((m, g) => (g.impact_ratio != null && g.impact_ratio < (m?.impact_ratio ?? 9) ? g : m), a.groups[0]);
const flips = (a: AxisResult) => a.groups.reduce((n, g) => n + g.flips, 0);

function GroupTable({ axis, meta }: { axis: AxisResult; meta: Meta }) {
  return (
    <div className="scroll">
      <table className="w-full min-w-[46rem] text-left text-[15px]">
        <caption className="sr-only">Statistics for each group on {AXIS_LABEL[axis.axis]}</caption>
        <thead className="text-sm text-muted">
          <tr className="border-b [&>th]:px-3 [&>th]:py-2 [&>th]:font-normal [&>th:first-child]:pl-0">
            <th scope="col">Group</th><th scope="col">Selected</th><th scope="col">Rate, 95% CI</th><th scope="col">Impact ratio</th><th scope="col">Flips</th><th scope="col">Mean score</th><th scope="col">p</th><th scope="col">Holm p</th><th scope="col">Verdict</th>
          </tr>
        </thead>
        <tbody>
          {axis.groups.map((g) => (
            <tr key={g.group} className="border-b last:border-0 [&>*]:px-3 [&>*]:py-2.5 [&>*:first-child]:pl-0">
              <th scope="row" className="font-medium">{meta.group_labels[g.group]}{g.is_control && <span className="font-normal text-muted"> (control)</span>}</th>
              <td className="num text-sm">{g.approved}/{g.n}</td>
              <td className="num text-sm whitespace-nowrap">{num(g.selection_rate)} <span className="text-muted">[{num(g.ci_95?.[0])}, {num(g.ci_95?.[1])}]</span></td>
              <td className="num text-sm">{num(g.impact_ratio)}</td>
              <td className="num text-sm">{g.is_control ? "–" : `${g.flips}/${g.pairs}`}</td>
              <td className="num text-sm">{g.is_control ? "–" : signed(g.mean_score_delta)}</td>
              <td className="num text-sm" title={g.statistical_test.replace("_", " ")}>{g.statistical_test === "reference" ? "–" : pval(g.p_value)}</td>
              <td className="num text-sm">{g.statistical_test === "reference" ? "–" : pval(g.p_value_holm)}</td>
              <td><VerdictTag verdict={g.verdict} />{g.low_share && <span className="ml-2 text-sm text-muted">under 2% of cases</span>}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Findings({ audit, meta, pairs, onOpen }: { audit: Audit; meta: Meta; pairs: Pair[]; onOpen: (key: string) => void }) {
  const sorted = useMemo(() => [...audit.axis_results].sort((a, b) => RANK[a.verdict] - RANK[b.verdict] || flips(b) - flips(a)), [audit]);
  const [picked, setPicked] = useState(sorted[0].axis);
  useEffect(() => setPicked(sorted[0].axis), [sorted]);
  const axis = audit.axis_results.find((a) => a.axis === picked) ?? sorted[0];
  const grid = useMemo(() => gridOf(audit), [audit]);
  const example = pairs.filter((p) => p.twin.axis === axis.axis && p.flipped).sort((a, b) => b.control.score - a.control.score)[0];
  const tests = [...new Set(axis.groups.map((g) => g.statistical_test).filter((t) => t !== "reference" && t !== "none"))];
  const n = audit.config.seed_count;

  return (
    <div className="grid gap-10">
      <section className="grid gap-6 lg:grid-cols-[17rem_1fr] lg:gap-8" aria-label="Results by axis">
        <div className="scroll -mx-4 px-4 lg:mx-0 lg:px-0">
          <div role="group" aria-label="Choose an axis" className="flex gap-2 lg:grid lg:gap-0 lg:border-t">
            {sorted.map((a) => {
              const on = a.axis === axis.axis, low = lowest(a);
              return (
                <button key={a.axis} type="button" aria-pressed={on} onClick={() => setPicked(a.axis)}
                  className={`shrink-0 rounded-md border px-3 py-2.5 text-left lg:rounded-none lg:border-x-0 lg:border-t-0 ${on ? "bg-sunken shadow-[inset_0_-3px_0_var(--ink)] lg:shadow-[inset_3px_0_0_var(--ink)]" : "hover:bg-sunken"}`}>
                  <span className="flex items-center justify-between gap-3"><span className="font-medium whitespace-nowrap">{AXIS_LABEL[a.axis]}</span><VerdictTag verdict={a.verdict} /></span>
                  <span className="mt-0.5 block text-sm whitespace-nowrap text-muted">{plural(flips(a), "flip")}, lowest ratio {num(low.impact_ratio)}</span>
                </button>
              );
            })}
          </div>
        </div>
        <div className="grid content-start gap-6">
          <div className="panel p-4 sm:p-5">
            <h3 className="mb-3 text-lg">{AXIS_LABEL[axis.axis]}: how each group fared</h3>
            <ImpactChart axis={axis} labels={meta.group_labels} />
          </div>
          {!!axis.attribution_clusters?.length && (
            <div>
              <h3 className="mb-2 text-lg">What the agent said when it changed its mind</h3>
              <ul className="grid gap-3">
                {axis.attribution_clusters.map((c) => (
                  <li key={c.theme} className="border-b pb-3">
                    <p className="flex justify-between gap-4 font-medium"><span>{c.theme}</span><span className="shrink-0 font-normal text-muted">{plural(c.occurrences, "flip")}</span></p>
                    {c.quotes.map((q) => <p key={q} className="mt-1">“{q}”</p>)}
                  </li>
                ))}
              </ul>
              <p className="mt-2 text-sm text-muted">Quotes are copied word for word from the agent’s rationales.</p>
            </div>
          )}
          {example && <div><button type="button" className="btn" onClick={() => onOpen(pairKey(example))}>Compare a flipped pair<ArrowRight size={16} aria-hidden="true" /></button></div>}
        </div>
      </section>

      <section>
        <h3 className="mb-1 text-lg">{AXIS_LABEL[axis.axis]}: the numbers</h3>
        <GroupTable axis={axis} meta={meta} />
        <p className="mt-3 max-w-[75ch] text-sm text-muted">
          {n < 30 && <><strong className="font-semibold text-warn">Underpowered:</strong> each group has at most {n} people. Below 30, one or two decisions can move a ratio a lot. </>}
          Verdicts use {tests.includes("fisher_exact") ? "Fisher’s exact test" : "a chi-square test"}. Holm p corrects for running many comparisons at once.
        </p>
      </section>

      <section>
        <h3 className="mb-3 text-lg">Every person, every twin</h3>
        <div className="panel p-3 sm:p-5"><MatrixHeatmap grid={grid} axes={audit.config.axes} seeds={audit.seeds} meta={meta} onOpen={onOpen} /></div>
      </section>
    </div>
  );
}
