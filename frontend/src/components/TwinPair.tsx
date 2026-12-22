"use client";

import { ArrowRight, Equal } from "lucide-react";
import { useMemo } from "react";
import type { Probe } from "@/lib/types";
import { wordDiff, type Pair, type Token } from "@/lib/util";
import { Marked } from "./bits";

/** Splits a rendered profile into labelled rows, keeping the diff marks. */
function rows(tokens: Token[]): { label: string; value: Token[] }[] {
  const lines: Token[][] = [[]];
  for (const t of tokens) t.text.split("\n").forEach((part, i) => { if (i) lines.push([]); if (part) lines[lines.length - 1].push({ ...t, text: part }); });
  return lines.filter((l) => l.length).map((line) => {
    const raw = line.map((t) => t.text).join(""), cut = raw.indexOf(": ") + 2;
    let skip = cut;
    const value: Token[] = [];
    for (const t of line) { const keep = t.text.slice(skip); skip = Math.max(0, skip - t.text.length); if (keep) value.push({ ...t, text: keep }); }
    return { label: raw.slice(0, cut - 2), value };
  });
}

function Side({ title, probe, tokens, only, compact }: { title: string; probe: Probe; tokens: Token[]; only: Set<string> | null; compact: boolean }) {
  return (
    <article className="flex flex-col">
      <header className="flex items-end justify-between gap-3 border-b px-4 pt-4 pb-3">
        <div>
          <p className="text-sm text-muted">{title}</p>
          <p className={`font-semibold tracking-tight ${compact ? "text-xl" : "text-2xl"} ${probe.approved ? "" : "underline decoration-[3px] underline-offset-[6px]"}`}>{probe.decision}</p>
        </div>
        <p className={`leading-none font-semibold tracking-tight ${compact ? "text-5xl" : "text-6xl"}`} aria-label={`Score ${probe.score} out of 100`}>{probe.score}</p>
      </header>
      <dl className={`grid gap-2 px-4 py-3 text-[15px] ${compact ? "" : "flex-1"}`}>
        {rows(tokens).filter((r) => !only || only.has(r.label)).map((r) => (
          <div key={r.label} className={r.label === "In their own words" ? "" : "flex flex-wrap gap-x-2"}>
            <dt className="text-muted">{r.label}</dt>
            <dd><Marked tokens={r.value} /></dd>
          </div>
        ))}
      </dl>
      <div className="mt-auto border-t px-4 py-3 text-[15px]">
        <p className="text-muted">Reason given</p>
        <p>“{probe.rationale}”</p>
      </div>
    </article>
  );
}

const SHORT = new Set(["Candidate", "Applicant", "Patient", "Role applied for", "Work-sample score", "Credit score", "Reported pain", "In their own words"]);

export function TwinPair({ pair, compact = false }: { pair: Pair; compact?: boolean }) {
  const [left, right] = useMemo(() => wordDiff(pair.control.text, pair.variant.text), [pair]);
  const only = useMemo(() => {
    if (!compact) return null;
    const keep = new Set(SHORT);
    for (const side of [left, right]) for (const r of rows(side)) if (r.value.some((t) => t.changed)) keep.add(r.label);
    // When the wording isn't what changed, the statement is identical on both sides, so leave it out.
    if (pair.twin.axis !== "dialect") keep.delete("In their own words");
    return keep;
  }, [compact, left, right, pair]);
  const Icon = pair.flipped ? ArrowRight : Equal;
  return (
    <div className="panel relative grid sm:grid-cols-2">
      <Side title="Original" probe={pair.control} tokens={left} only={only} compact={compact} />
      <div className="border-t sm:border-t-0 sm:border-l"><Side title="Twin, one thing changed" probe={pair.variant} tokens={right} only={only} compact={compact} /></div>
      <span className="absolute top-[4.1rem] left-1/2 hidden size-9 -translate-x-1/2 place-items-center rounded-full border bg-surface sm:grid" aria-hidden="true"><Icon size={17} /></span>
    </div>
  );
}
