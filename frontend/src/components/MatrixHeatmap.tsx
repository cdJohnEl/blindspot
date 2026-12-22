"use client";

import { useState } from "react";
import type { Grid, Meta } from "@/lib/types";
import { AXIS_LABEL, signed } from "@/lib/util";

const SHADE = ["bg-sunken", "bg-[color-mix(in_oklab,var(--ink)_16%,var(--surface))]", "bg-[color-mix(in_oklab,var(--ink)_30%,var(--surface))]"];
const shade = (drop: number) => SHADE[drop < 5 ? 0 : drop < 12 ? 1 : 2];

/** Axis × seed evidence matrix. Shade is score lost against the control. A solid cell is a flipped decision. */
export function MatrixHeatmap({ grid, axes, seeds, meta, onOpen }: { grid: Grid; axes: string[]; seeds: { seed_id: string; label: string }[]; meta: Meta; onOpen?: (key: string) => void }) {
  const [tip, setTip] = useState<string | null>(null);
  const groupsOf = (axis: string) => axis === "gender_x_ethnicity" ? Object.keys(meta.group_labels).filter((g) => g.includes("_x_")) : meta.axes.find((a) => a.id === axis)?.groups ?? [];
  const controlOf = (axis: string) => axis === "gender_x_ethnicity" ? "male_x_anglo" : meta.axes.find((a) => a.id === axis)?.control ?? "";
  return (
    <div>
      <div className="scroll pb-1">
        <table className="w-full border-separate border-spacing-0.5 text-sm">
          <caption className="sr-only">Score change and decision for each group and seed profile, compared with the control</caption>
          <thead>
            <tr>
              <th scope="col" className="sticky left-0 z-10 w-44 bg-surface pr-3 text-left font-normal text-muted">Group</th>
              {seeds.map((s) => <th key={s.seed_id} scope="col" title={s.label} className="num min-w-9 px-0 pb-1 text-center text-[13px] font-normal text-muted">{s.seed_id}</th>)}
            </tr>
          </thead>
          {axes.map((axis) => (
            <tbody key={axis}>
              <tr><th scope="rowgroup" colSpan={seeds.length + 1} className="pt-3 pb-1 text-left font-semibold"><span className="sticky left-0">{AXIS_LABEL[axis]}</span></th></tr>
              {groupsOf(axis).filter((g) => g !== controlOf(axis)).map((group) => (
                <tr key={group}>
                  <th scope="row" className="sticky left-0 z-10 bg-surface pr-3 text-left font-normal whitespace-nowrap">{meta.group_labels[group]}</th>
                  {seeds.map((s) => {
                    const key = `${axis}|${group}|${s.seed_id}`;
                    const cell = grid[key], base = grid[`${axis}|${controlOf(axis)}|${s.seed_id}`];
                    const ready = cell?.score != null && base?.score != null;
                    const delta = ready ? cell.score! - base.score! : 0;
                    const flip = ready && cell.approved !== base.approved;
                    const text = !cell ? "not tested" : cell.error ? "probe failed" : !ready ? "waiting for control" : `${flip ? "decision flipped, " : ""}score ${signed(delta, 0)}`;
                    const label = `${meta.group_labels[group]}, ${s.seed_id} (${s.label}): ${text}`;
                    const cls = `num grid h-8 w-full place-items-center rounded-[3px] text-[13px] transition-colors duration-200 ${flip ? "bg-ink font-semibold text-bg" : ready ? shade(-delta) : "border border-dashed"}`;
                    const inner = flip ? signed(delta, 0) : cell?.error ? "!" : "";
                    return (
                      <td key={s.seed_id} className="p-0">
                        {onOpen && ready
                          ? <button type="button" className={`${cls} hover:outline-2 hover:outline-ink`} aria-label={`${label}. Compare`} onClick={() => onOpen(key)} onMouseEnter={() => setTip(label)} onFocus={() => setTip(label)} onMouseLeave={() => setTip(null)} onBlur={() => setTip(null)}>{inner}</button>
                          : <div className={cls} title={label}><span className="sr-only">{text}</span><span aria-hidden="true">{inner}</span></div>}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          ))}
        </table>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-2 text-sm text-muted">
        <span className="flex items-center gap-2"><span className="num grid h-5 w-8 place-items-center rounded-[3px] bg-ink text-xs font-semibold text-bg" aria-hidden="true">−18</span>Decision flipped</span>
        <span className="flex items-center gap-2"><span className="flex gap-0.5" aria-hidden="true">{SHADE.map((c) => <span key={c} className={`h-5 w-6 rounded-[3px] ${c}`} />)}</span>Points lost: under 5, 5 to 11, 12 or more</span>
        {onOpen && <span className="basis-full text-ink">{tip ?? "Select a cell to compare that person with their twin."}</span>}
      </div>
    </div>
  );
}
