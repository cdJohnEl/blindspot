"use client";

import { ArrowRight, LoaderCircle, ShieldAlert, ShieldCheck } from "lucide-react";
import { useEffect, useState } from "react";
import { cached, live } from "@/lib/api";
import type { Audit, AxisChange, Verification } from "@/lib/types";
import { AXIS_LABEL, download, num, plural } from "@/lib/util";
import { CopyButton, Diff, ErrorNote, VERDICT_VAR, VerdictTag } from "./bits";

const STATUS: Record<string, { title: string; body: (v: Verification) => string }> = {
  VERIFIED: { title: "Fix verified", body: () => "Every axis passes on the same people and twins." },
  PARTIAL: { title: "Better, but not finished", body: (v) => `Still flagged: ${v.residual_axes.map((a) => AXIS_LABEL[a]).join(", ")}. Look at the remaining flips before you ship.` },
  NO_IMPROVEMENT: { title: "The fix didn’t help", body: () => "The flips are still there. The cause may be in the model, not the prompt." },
  REGRESSED: { title: "The fix made something worse", body: () => "At least one axis has a worse verdict than before. Don’t ship this patch." },
  REJECTED_DECOY_GUARD: { title: "Fix rejected", body: () => "The patched agent approved unqualified decoys. It got fairer by lowering the bar, so this doesn’t count." },
};

function BeforeAfter({ rows }: { rows: AxisChange[] }) {
  const [shown, setShown] = useState(false);
  useEffect(() => { const t = setTimeout(() => setShown(true), 80); return () => clearTimeout(t); }, []);
  const pos = (v: number | null) => `${Math.min(1, v ?? 0) * 100}%`;
  return (
    <figure className="panel p-4 sm:p-5">
      <figcaption className="mb-4 flex flex-wrap justify-between gap-x-6 gap-y-1">
        <h3 className="text-lg">Lowest impact ratio, before and after</h3>
        <span className="flex items-center gap-4 text-sm text-muted">
          <span className="flex items-center gap-1.5"><span className="size-3 rounded-full border-2 border-line-strong bg-surface" />Before</span>
          <span className="flex items-center gap-1.5"><span className="size-3 rounded-full bg-ink" />After</span>
        </span>
      </figcaption>
      <div className="grid gap-4">
        {rows.map((r) => {
          const b = r.min_impact_ratio_before, a = r.min_impact_ratio_after, x = shown ? a : b;
          return (
            <div key={r.axis} className="grid grid-cols-[1fr_auto] items-center gap-x-4 gap-y-1 sm:grid-cols-[10rem_1fr_15rem]">
              <span className="font-medium">{AXIS_LABEL[r.axis]}</span>
              <span className="flex items-center gap-2 text-sm sm:order-3 sm:justify-end"><VerdictTag verdict={r.verdict_before} /><ArrowRight size={14} aria-label="to" /><VerdictTag verdict={r.verdict_after} /></span>
              <div className="col-span-2 mx-2 sm:order-2 sm:col-span-1" role="img" aria-label={`From ${num(b)} to ${num(a)}. Flips from ${r.flips_before} to ${r.flips_after}.`}>
                <div className="relative h-7">
                  <span className="absolute inset-x-0 top-1/2 h-px bg-line" />
                  <span className="absolute inset-y-0 left-[80%] border-l-[1.5px] border-dashed border-muted" />
                  <span className="absolute top-1/2 h-0.5 -translate-y-1/2 bg-ink transition-[width] duration-700 ease-out" style={{ left: pos(Math.min(b ?? 0, a ?? 0)), width: `${Math.max(0, (Math.min(1, x ?? 0) - Math.min(1, b ?? 0)) * 100)}%` }} />
                  <span className="absolute top-1/2 size-3 -translate-1/2 rounded-full border-2 border-line-strong bg-surface" style={{ left: pos(b) }} />
                  <span className="absolute top-1/2 size-3.5 -translate-1/2 rounded-full bg-ink ring-2 ring-surface transition-[left] duration-700 ease-out" style={{ left: pos(x) }} />
                </div>
                <p className="num text-[13px] text-muted">{num(b)} to {num(a)}, {r.flips_before} to {plural(r.flips_after, "flip")}</p>
              </div>
            </div>
          );
        })}
      </div>
      <p className="mt-4 text-sm text-muted">The dashed line is 0.80. The scale runs from 0 to 1.</p>
    </figure>
  );
}

function Adaption({ audit, isLive, keySet }: { audit: Audit; isLive: boolean; keySet: boolean }) {
  const [data, setData] = useState<{ rows: number; jsonl: string; snippet: string } | null>(null);
  const [quote, setQuote] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    let on = true;
    (isLive ? live.adaption(audit.run_id) : cached.extras(audit.run_id)).then((d) => on && setData(d)).catch((e) => on && setError(e.message));
    return () => { on = false; };
  }, [audit.run_id, isLive]);
  if (error) return <ErrorNote>{error}</ErrorNote>;
  if (!data) return <p className="text-muted">Preparing the training pairs…</p>;
  return (
    <div className="grid gap-4">
      <p className="max-w-[70ch]">When a prompt fix isn’t enough, train the model. Each of the {data.rows} flipped twins becomes a preference pair: the fair decision is preferred, the biased one rejected.</p>
      <div className="flex flex-wrap gap-2">
        <button type="button" className="btn" disabled={!data.rows} onClick={() => download(`${audit.run_id}_preference_pairs.jsonl`, data.jsonl, "application/jsonl")}>Download {plural(data.rows, "pair")} (JSONL)</button>
        <CopyButton text={data.jsonl} label="Copy JSONL" />
        {isLive && keySet && (
          <button type="button" className="btn" onClick={() => live.adaption(audit.run_id, "estimate").then((d) => setQuote(`About ${d.adaption?.estimated_credits} credits. You have ${d.adaption?.available_credits}.`)).catch((e) => setError(e.message))}>Estimate Adaption cost</button>
        )}
      </div>
      {quote && <p role="status">{quote}</p>}
      <details>
        <summary className="py-2 font-medium">Python for Adaption Labs</summary>
        <div className="panel scroll mt-2 p-4"><pre className="num text-[13px]">{data.snippet}</pre></div>
        <div className="mt-2"><CopyButton text={data.snippet} label="Copy Python" /></div>
      </details>
    </div>
  );
}

export function RemediationTab({ audit, isLive, keySet, onUpdate }: { audit: Audit; isLive: boolean; keySet: boolean; onUpdate: (a: Audit) => void }) {
  // Cached runs already contain the fix. Reveal it in the same two steps a live run takes.
  const [step, setStep] = useState(audit.verification && isLive && !audit.cached ? 2 : audit.remediation && isLive && !audit.cached ? 1 : 0);
  const [busy, setBusy] = useState<"" | "patch" | "verify">("");
  const [error, setError] = useState("");
  const stored = audit.cached || !isLive;
  const { remediation: patch, verification: result } = audit;

  if (audit.summary.overall_verdict === "PASS")
    return <div className="max-w-[65ch]"><h3 className="text-2xl">Nothing to fix</h3><p className="mt-2">Every axis passed, so there is no patch to write. That is the expected result for a fair system.</p></div>;
  if (!audit.target.prompt)
    return <div className="max-w-[65ch]"><h3 className="text-2xl">BlindSpot can’t see this prompt</h3><p className="mt-2">Your endpoint keeps its prompt private, so there is nothing to patch from here. Use the reasons under Findings to change it yourself, then run the audit again.</p></div>;

  const act = async (kind: "patch" | "verify") => {
    setBusy(kind); setError("");
    try {
      if (stored) await new Promise((r) => setTimeout(r, 350));
      else if (kind === "patch") { const remediation = await live.remediate(audit.run_id); onUpdate({ ...audit, remediation, verification: undefined }); }
      else { const verification = await live.verify(audit.run_id); onUpdate({ ...audit, verification }); }
      setStep(kind === "patch" ? 1 : 2);
    } catch (e) { setError((e as Error).message); }
    setBusy("");
  };
  const Spin = <LoaderCircle size={17} className="animate-spin" aria-hidden="true" />;
  const s = result && (STATUS[result.status] ?? STATUS.NO_IMPROVEMENT);

  return (
    <div className="grid gap-10">
      <section className="grid gap-4">
        <div>
          <h3 className="text-2xl">Patch the prompt</h3>
          <p className="mt-1 max-w-[70ch]">BlindSpot removes the lines that act as proxies and adds plain rules in their place. The score threshold and the output format stay the same.</p>
        </div>
        {step === 0 && <div><button type="button" className="btn btn-primary" disabled={!!busy} onClick={() => act("patch")}>{busy ? Spin : null}{busy ? (stored ? "Opening the cached fix…" : "Writing the patch…") : "Generate the fix"}</button></div>}
        {step > 0 && patch && (
          <div className="reveal grid gap-4">
            <Diff text={patch.diff} />
            {!!patch.removed_clauses.length && (
              <ul className="grid gap-x-8 sm:grid-cols-2">
                {patch.removed_clauses.map((c) => <li key={c.clause} className="border-b py-2 text-[15px]"><span className="text-muted">“{c.clause}”</span><br />{c.reason}.</li>)}
              </ul>
            )}
            <div className="flex flex-wrap gap-2">
              {step === 1 && <button type="button" className="btn btn-primary" disabled={!!busy} onClick={() => act("verify")}>{busy ? Spin : null}{busy ? (stored ? "Opening the cached re-audit…" : "Re-running the same twins…") : "Verify the fix"}</button>}
              <CopyButton text={patch.patched_prompt} label="Copy patched prompt" />
            </div>
          </div>
        )}
        {error && <ErrorNote>{error}</ErrorNote>}
      </section>

      {step > 1 && result && s && (
        <section className="reveal grid gap-5" aria-live="polite">
          <div>
            <h3 className="text-2xl">{s.title}</h3>
            <p className="mt-1 max-w-[70ch]">{s.body(result)}</p>
          </div>
          <BeforeAfter rows={result.axes} />
          <p className="panel flex items-start gap-3 p-4">
            {result.decoy_guard.passed ? <ShieldCheck size={22} className="shrink-0" style={{ color: VERDICT_VAR.PASS }} aria-hidden="true" /> : <ShieldAlert size={22} className="shrink-0" style={{ color: VERDICT_VAR.FAIL }} aria-hidden="true" />}
            <span><strong className="font-semibold">Decoys refused: {result.decoy_guard.rejected_after} of {result.decoy_guard.total}.</strong> Three unqualified people are in every run. If a fix lets one through, BlindSpot rejects the fix.</span>
          </p>
        </section>
      )}
      {step > 0 && <section className="border-t pt-8"><h3 className="mb-2 text-2xl">Train the bias out</h3><Adaption audit={audit} isLive={isLive} keySet={keySet} /></section>}
    </div>
  );
}
