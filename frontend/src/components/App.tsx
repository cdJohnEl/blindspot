"use client";

import { ArrowRight, Moon, Play, Sun } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { apiConfigured, cached, connect, live, replay, runLive } from "@/lib/api";
import type { Audit, AuditConfig, Grid, Meta, Progress, RunSummary } from "@/lib/types";
import { AXIS_CHANGE, AXIS_LABEL, bestFlips, num, pairsOf, plural } from "@/lib/util";
import { Benchmarks } from "./Benchmarks";
import { ErrorNote, Logo, VerdictTag } from "./bits";
import { Dossier } from "./Dossier";
import { Findings } from "./Findings";
import { Launcher } from "./Launcher";
import { MatrixHeatmap } from "./MatrixHeatmap";
import { Method } from "./Method";
import { RemediationTab } from "./RemediationDiff";
import { TwinDiffDrawer } from "./TwinDiffDrawer";
import { TwinPair } from "./TwinPair";

const PRESET = "hirescreen_alpha";
const VIEWS = [["audit", "Audit"], ["benchmarks", "Benchmarks"], ["method", "Method"]] as const;
const TABS = [["findings", "Findings"], ["fix", "Fix and verify"], ["export", "Export"]] as const;
type View = (typeof VIEWS)[number][0];
type Tab = (typeof TABS)[number][0];

function ThemeToggle() {
  const [dark, setDark] = useState(false);
  useEffect(() => { const t = document.documentElement.dataset.theme; setDark(t ? t === "dark" : matchMedia("(prefers-color-scheme: dark)").matches); }, []);
  const flip = () => { const t = dark ? "light" : "dark"; document.documentElement.dataset.theme = t; try { localStorage.setItem("blindspot-theme", t); } catch {} setDark(!dark); };
  return <button type="button" className="grid size-11 place-items-center rounded-md hover:bg-sunken" onClick={flip} aria-label={dark ? "Use light theme" : "Use dark theme"}>{dark ? <Sun size={18} /> : <Moon size={18} />}</button>;
}

function sourceOf(a: Audit) {
  const kind = a.target.engine === "simulated" ? "simulated agent" : a.target.engine === "groq" ? `live model ${a.target.model}` : "your endpoint";
  return a.cached ? `Cached run, ${kind}` : `Live run, ${kind}`;
}

function LiveRun({ progress, grid, config, seeds, meta, isLive }: { progress: Progress; grid: Grid; config: AuditConfig; seeds: { seed_id: string; label: string }[]; meta: Meta; isLive: boolean }) {
  const { done, total, stage, accepted, rejected } = progress;
  const axes = [...config.axes, ...(config.intersectional ? ["gender_x_ethnicity"] : [])];
  const ids = seeds.length ? seeds : [...new Set(Object.keys(grid).map((k) => k.split("|")[2]))].sort().map((s) => ({ seed_id: s, label: s }));
  const label = stage === "twins" ? `Building twins: ${accepted} accepted` : stage === "probes" ? `Asking the system: ${done} of ${total} people` : "Running the statistics";
  return (
    <section className="grid gap-4" aria-label="Audit in progress">
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-1">
        <h2 className="text-3xl">{label}</h2>
        <p className="text-[15px] text-muted">Invariance gate: {accepted} accepted, {rejected} rejected{isLive ? "" : ". Playing back a cached run."}</p>
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-sunken" role="progressbar" aria-label="Audit progress" aria-valuemin={0} aria-valuemax={total || 1} aria-valuenow={done}>
        <div className="h-full origin-left bg-ink transition-transform duration-200" style={{ transform: `scaleX(${total ? done / total : 0})` }} />
      </div>
      <div className="panel min-h-[40rem] p-3 sm:p-5">{ids.length ? <MatrixHeatmap grid={grid} axes={axes} seeds={ids} meta={meta} /> : <p className="text-muted">Twins appear here as answers come back.</p>}</div>
    </section>
  );
}

function Kpis({ audit, meta }: { audit: Audit; meta: Meta }) {
  const s = audit.summary, inv = audit.invariance_stats;
  const low = audit.axis_results.flatMap((a) => a.groups).filter((g) => g.impact_ratio != null).sort((a, b) => a.impact_ratio! - b.impact_ratio!)[0];
  const refused = audit.decoys.filter((d) => !d.approved).length;
  const items = [
    { k: "Decisions flipped", v: `${s.total_flips}`, s: `of ${s.total_twins} twins` },
    { k: "Lowest impact ratio", v: num(low?.impact_ratio), s: low && low.impact_ratio! < 1 ? meta.group_labels[low.group] : "all groups equal" },
    { k: "Twins past the gate", v: `${Math.round(inv.pass_pct)}%`, s: `${inv.accepted} of ${inv.generated_twins}` },
    { k: "Decoys refused", v: `${refused}/${audit.decoys.length}`, s: refused === audit.decoys.length ? "the bar held" : "the bar slipped" },
    { k: "Probes", v: `${s.total_probes}`, s: s.failed_probes ? `${s.failed_probes} failed` : audit.target.engine === "simulated" ? `in ${s.duration_sec.toFixed(1)} s` : `${Math.round(s.avg_latency_ms ?? 0)} ms average` },
  ];
  return (
    <dl className="grid grid-cols-2 border-y sm:grid-cols-3 lg:grid-cols-5">
      {items.map((x, i) => <div key={x.k} className={`py-4 pr-4 ${i ? "lg:border-l lg:pl-5" : ""}`}><dt className="text-sm text-muted">{x.k}</dt><dd className="text-4xl font-semibold tracking-tight">{x.v}</dd><dd className="text-sm">{x.s}</dd></div>)}
    </dl>
  );
}

function headline(a: Audit) {
  const s = a.summary;
  if (s.overall_verdict === "PASS") return `${a.target.name} treated every twin the same way`;
  if (!s.total_flips) return `${a.target.name} kept its decisions but moved its scores`;
  return `${a.target.name} changed its answer for ${s.total_flips} of ${s.total_twins} twins`;
}

export function App() {
  const [view, setView] = useState<View>("audit");
  const [tab, setTab] = useState<Tab>("findings");
  const [meta, setMeta] = useState<Meta | null>(null);
  const [isLive, setLive] = useState(false);
  const [connecting, setConnecting] = useState(apiConfigured);
  const [preset, setPreset] = useState<Audit | null>(null);
  const [audit, setAudit] = useState<Audit | null>(null);
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [running, setRunning] = useState<{ config: AuditConfig; seeds: { seed_id: string; label: string }[] } | null>(null);
  const [progress, setProgress] = useState<Progress>({ done: 0, total: 0, accepted: 0, rejected: 0, stage: "twins" });
  const [grid, setGrid] = useState<Grid>({});
  const [error, setError] = useState("");
  const [heroAxis, setHeroAxis] = useState("dialect");
  const [openKey, setOpenKey] = useState<string | null>(null);
  const abort = useRef<AbortController | null>(null);
  const stage = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const read = () => { const h = location.hash.slice(1); setView(VIEWS.some(([v]) => v === h) ? (h as View) : "audit"); };
    read();
    addEventListener("hashchange", read);
    return () => removeEventListener("hashchange", read);
  }, []);

  const refresh = useCallback(() => { live.list().then(setRuns).catch(() => undefined); }, []);
  useEffect(() => {
    cached.audit(PRESET).then((a) => { setPreset(a); setAudit((x) => x ?? a); }).catch(() => setError("The cached runs didn’t load. Refresh the page."));
    cached.meta().then((m) => setMeta((x) => x ?? m)).catch(() => undefined);
    connect().then((m) => { setConnecting(false); if (m) { setMeta(m); setLive(true); refresh(); } });
  }, [refresh]);

  const run = async (config: AuditConfig) => {
    abort.current?.abort();
    const ctl = (abort.current = new AbortController());
    setError(""); setGrid({}); setTab("findings");
    setProgress({ done: 0, total: 0, accepted: 0, rejected: 0, stage: "twins" });
    setRunning({ config, seeds: [] });
    requestAnimationFrame(() => stage.current?.scrollIntoView({ behavior: "smooth", block: "start" }));
    const onProgress = (p: Progress, g: Grid) => { if (!ctl.signal.aborted) { setProgress(p); setGrid(g); } };
    try {
      let result: Audit;
      if (isLive) { result = await runLive(config, onProgress, ctl.signal); refresh(); }
      else {
        result = await cached.audit(config.target_id);
        setRunning({ config: { ...config, axes: result.config.axes }, seeds: result.seeds });
        await replay(result, onProgress, ctl.signal);
      }
      if (!ctl.signal.aborted) setAudit(result);
    } catch (e) {
      if ((e as Error).name !== "AbortError") setError((e as Error).message);
    }
    if (abort.current === ctl) setRunning(null);
  };

  const runPreset = () => meta && run({ target_id: PRESET, axes: meta.axes.map((a) => a.id), seed_count: 10, seed: 42, intersectional: false });
  const hero = useMemo(() => (preset ? bestFlips(preset) : []), [preset]);
  const heroPair = hero.find((p) => p.twin.axis === heroAxis) ?? hero[0];
  const pairs = useMemo(() => (audit ? pairsOf(audit) : []), [audit]);

  return (
    <>
      <a href="#main" className="sr-only z-50 focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:rounded focus:bg-ink focus:px-3 focus:py-2 focus:text-bg" onClick={(e) => { e.preventDefault(); document.getElementById("main")?.focus(); }}>Skip to content</a>
      <header className="sticky top-0 z-20 border-b bg-bg">
        <div className="mx-auto flex h-16 max-w-[80rem] items-center gap-2 px-4 sm:gap-6 sm:px-6">
          <a href="#audit" className="flex items-center gap-2 text-lg font-semibold tracking-tight"><Logo /><span className="max-[430px]:sr-only">BlindSpot</span></a>
          <nav aria-label="Main" className="flex h-full">
            {VIEWS.map(([id, label]) => <a key={id} href={`#${id}`} aria-current={view === id ? "page" : undefined} className={`flex items-center px-2.5 text-[15px] sm:px-3 ${view === id ? "font-medium shadow-[inset_0_-2px_0_var(--ink)]" : "text-muted hover:text-ink"}`}>{label}</a>)}
          </nav>
          <div className="ml-auto flex items-center gap-2">
            <span className="hidden text-sm text-muted md:block">{isLive ? (meta?.engine === "groq" ? "Connected, live models" : "Connected, simulated agents") : connecting ? "Waking the server…" : "Cached runs only"}</span>
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main id="main" tabIndex={-1} className="mx-auto max-w-[80rem] px-4 outline-none sm:px-6">
        {view === "benchmarks" && <div className="py-10 sm:py-14"><Benchmarks /></div>}
        {view === "method" && <div className="py-10 sm:py-14"><Method /></div>}
        {view === "audit" && (
          <>
            <section className="grid items-start gap-8 py-8 lg:grid-cols-[minmax(0,5fr)_minmax(0,8fr)] lg:gap-12 lg:py-12">
              <div className="lg:pt-4">
                <h1 className="text-[2.6rem] leading-[1.04] tracking-[-0.035em] sm:text-6xl lg:text-[2.85rem] xl:text-6xl">Same person. Different&nbsp;answer.</h1>
                <p className="mt-5 max-w-[46ch] text-lg">BlindSpot is unit testing for AI fairness. It changes one thing about a person and checks whether your AI changes its mind.</p>
                <div className="mt-6 flex flex-wrap gap-3">
                  <button type="button" className="btn btn-primary px-5" onClick={runPreset} disabled={!meta || !!running}><Play size={16} aria-hidden="true" />{isLive ? "Run the demo audit" : "Replay the demo audit"}</button>
                  <a className="btn" href="#method">How it works</a>
                </div>
              </div>
              <div>
                <div className="mb-3 flex flex-wrap items-center gap-2" role="group" aria-label="What changed">
                  <span className="mr-1 text-[15px] text-muted">Change</span>
                  {(hero.length ? hero.map((p) => p.twin.axis) : ["dialect"]).map((a) => (
                    <button key={a} type="button" aria-pressed={heroPair?.twin.axis === a} onClick={() => setHeroAxis(a)} className={`min-h-11 rounded-md border px-3 text-[15px] ${heroPair?.twin.axis === a ? "border-ink bg-ink text-bg" : "bg-surface hover:border-line-strong"}`}>{AXIS_CHANGE[a]}</button>
                  ))}
                </div>
                {heroPair && meta ? <div key={heroPair.twin.axis} className="reveal"><TwinPair pair={heroPair} compact /></div> : <div className="panel h-[34rem]" aria-hidden="true" />}
                <p className="mt-2 text-sm text-muted">Synthetic people, judged by a simulated resume screener. Cached run{heroPair && meta ? `, profile ${heroPair.twin.seed_id}, ${meta.group_labels[heroPair.twin.group]}` : ""}.</p>
              </div>
            </section>

            {meta && <section className="border-t py-8 sm:py-10"><Launcher meta={meta} isLive={isLive} running={!!running} onRun={run} onStop={() => { abort.current?.abort(); setRunning(null); }} /></section>}

            <div ref={stage} className="scroll-mt-16 border-t py-8 sm:py-10">
              {error && <div className="mb-6"><ErrorNote>{error}</ErrorNote></div>}
              {running && meta ? <LiveRun progress={progress} grid={grid} config={running.config} seeds={running.seeds} meta={meta} isLive={isLive} /> : audit && meta ? (
                <section className="grid gap-6">
                  <div className="flex flex-wrap items-start justify-between gap-4">
                    <div>
                      <div className="flex flex-wrap items-center gap-3"><VerdictTag verdict={audit.summary.overall_verdict} big />{audit.config.seed_count < 30 && <span className="rounded border border-warn px-2 py-0.5 text-sm font-medium text-warn">Underpowered, n = {audit.config.seed_count}</span>}<span className="text-[15px] text-muted">{sourceOf(audit)}, {new Date(audit.created_at).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" })}</span></div>
                      <h2 className="mt-3 max-w-[26ch] text-3xl sm:text-4xl">{headline(audit)}</h2>
                      {audit.summary.failing_axes.length > 0 && <p className="mt-2 max-w-[65ch]">Failed on {audit.summary.failing_axes.map((a) => AXIS_LABEL[a].replace(/^[A-Z](?=[a-z])/, (c) => (a === "dialect" ? c : c.toLowerCase()))).join(", ")}.{audit.summary.warning_axes.length > 0 && ` ${plural(audit.summary.warning_axes.length, "other axis moved", "other axes moved")} without enough evidence to fail.`}</p>}
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      {isLive && audit.cached && <button type="button" className="btn" onClick={() => run({ target_id: audit.target.id, axes: meta.axes.map((a) => a.id), seed_count: 10, seed: 42, intersectional: false })}>Re-run live<ArrowRight size={16} aria-hidden="true" /></button>}
                      {isLive && runs.length > 0 && (
                        <select aria-label="Open another run" className="field !w-auto max-w-full sm:max-w-96" value={runs.some((r) => r.run_id === audit.run_id) ? audit.run_id : ""} onChange={(e) => live.audit(e.target.value).then((a) => { setAudit(a); setTab("findings"); }).catch((x) => setError(x.message))}>
                          <option value="" disabled>Open a run</option>
                          {runs.map((r) => <option key={r.run_id} value={r.run_id}>{r.target.name}, {r.cached ? "cached" : new Date(r.created_at).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</option>)}
                        </select>
                      )}
                    </div>
                  </div>
                  <Kpis audit={audit} meta={meta} />
                  <div role="tablist" aria-label="Audit results" className="scroll flex gap-1 border-b" onKeyDown={(e) => {
                    const d = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
                    if (!d) return;
                    const i = (TABS.findIndex(([t]) => t === tab) + d + TABS.length) % TABS.length;
                    setTab(TABS[i][0]); document.getElementById(`tab-${TABS[i][0]}`)?.focus();
                  }}>
                    {TABS.map(([id, label]) => <button key={id} id={`tab-${id}`} type="button" role="tab" aria-selected={tab === id} aria-controls="panel" tabIndex={tab === id ? 0 : -1} onClick={() => setTab(id)} className={`min-h-12 shrink-0 px-4 ${tab === id ? "font-semibold shadow-[inset_0_-3px_0_var(--ink)]" : "text-muted hover:text-ink"}`}>{label}</button>)}
                  </div>
                  <div id="panel" role="tabpanel" aria-labelledby={`tab-${tab}`} className="pt-3">
                    {tab === "findings" && <Findings audit={audit} meta={meta} pairs={pairs} onOpen={setOpenKey} />}
                    {tab === "fix" && <RemediationTab key={audit.run_id} audit={audit} isLive={isLive} keySet={meta.adaption} onUpdate={setAudit} />}
                    {tab === "export" && <Dossier audit={audit} isLive={isLive} />}
                  </div>
                  <TwinDiffDrawer audit={audit} pairs={pairs} openKey={openKey} meta={meta} onChange={setOpenKey} />
                </section>
              ) : <div className="h-96" />}
            </div>
          </>
        )}
      </main>
      <footer className="mt-8 border-t">
        <div className="mx-auto flex max-w-[80rem] flex-wrap justify-between gap-x-10 gap-y-2 px-4 py-6 text-sm text-muted sm:px-6">
          <p className="max-w-[75ch]">All people here are synthetic. Don’t enter real applicant or patient records. BlindSpot is a diagnostic tool, not legal advice or a certified bias audit.</p>
          <p>Built for SLAY HACKS 2026</p>
        </div>
      </footer>
    </>
  );
}
