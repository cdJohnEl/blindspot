import type { Audit, AuditConfig, Benchmarks, Extras, Grid, Meta, Progress, Remediation, RunSummary, Verification } from "./types";

const API = (process.env.NEXT_PUBLIC_API_URL ?? "").replace(/\/$/, "");
const V1 = `${API}/api/v1`;

async function json<T>(url: string, init?: RequestInit): Promise<T> {
  const r = await fetch(url, init);
  if (!r.ok) {
    const body = await r.json().catch(() => null);
    const d = body?.detail;
    throw new Error(typeof d === "string" ? d : Array.isArray(d) ? d.map((x) => x.msg).join(". ") : `The server returned an error (${r.status}).`);
  }
  return r.json();
}
const post = <T,>(url: string, body: unknown = {}) => json<T>(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export const cached = {
  id: (target: string) => `aud_cached_${target}`,
  audit: (target: string) => json<Audit>(`./golden/aud_cached_${target}.json`),
  extras: (runId: string) => json<Extras>(`./golden/${runId}.extras.json`),
  meta: () => json<Meta>("./golden/meta.json"),
  benchmarks: () => json<Benchmarks>("./golden/benchmarks.json"),
};

export const apiConfigured = !!API;

/** Resolves to live metadata, or null when no API is configured or reachable. Keeps trying for
 *  about 90 seconds, because free hosting puts idle servers to sleep. */
export async function connect(): Promise<Meta | null> {
  if (!API) return null;
  const until = Date.now() + 90_000;
  while (Date.now() < until) {
    try {
      return await json<Meta>(`${V1}/targets`, { signal: AbortSignal.timeout(30_000) });
    } catch {
      await new Promise((r) => setTimeout(r, 3000));
    }
  }
  return null;
}

export const live = {
  audit: (id: string) => json<Audit>(`${V1}/audits/${id}`),
  list: () => json<RunSummary[]>(`${V1}/audits`),
  remediate: (id: string) => post<Remediation>(`${V1}/audits/${id}/remediate`),
  verify: (id: string) => post<Verification>(`${V1}/audits/${id}/verify`),
  adaption: (id: string, mode: "jsonl" | "estimate" = "jsonl") => post<{ rows: number; jsonl: string; snippet: string; adaption?: { estimated_credits: number; available_credits: number } }>(`${V1}/audits/${id}/adaption-export`, { mode }),
  exportText: async (id: string, format: "json" | "md") => {
    const r = await fetch(`${V1}/audits/${id}/export?format=${format}`);
    if (!r.ok) throw new Error("The export failed. Try again.");
    return r.text();
  },
};

type OnProgress = (p: Progress, grid: Grid) => void;

export async function runLive(config: AuditConfig, onProgress: OnProgress, signal: AbortSignal): Promise<Audit> {
  const { run_id, stream_url } = await post<{ run_id: string; stream_url: string }>(`${V1}/audits`, config);
  const grid: Grid = {};
  const p: Progress = { done: 0, total: 0, accepted: 0, rejected: 0, stage: "twins" };
  await new Promise<void>((resolve, reject) => {
    const es = new EventSource(`${API}${stream_url}`);
    let frame = 0;
    const paint = () => { frame ||= requestAnimationFrame(() => { frame = 0; onProgress({ ...p }, { ...grid }); }); };
    const finish = (err?: Error) => { es.close(); cancelAnimationFrame(frame); if (err) reject(err); else resolve(); };
    const on = (name: string, fn: (d: any) => void) => es.addEventListener(name, (e) => { fn(JSON.parse((e as MessageEvent).data)); paint(); });
    signal.addEventListener("abort", () => finish(new DOMException("Stopped", "AbortError")));
    on("twin_generated", () => { p.accepted++; });
    on("invariance_rejected", () => { p.rejected++; });
    on("probe_complete", (d) => {
      p.stage = "probes"; p.done = d.done; p.total = d.total;
      for (const [axis, group, seed] of d.cells) grid[`${axis}|${group}|${seed}`] = { approved: d.approved, score: d.score, error: !!d.error };
    });
    on("stats_computed", () => { p.stage = "stats"; });
    es.addEventListener("audit_complete", () => finish());
    es.addEventListener("audit_error", (e) => finish(new Error(JSON.parse((e as MessageEvent).data).message)));
    es.onerror = () => { if (es.readyState === EventSource.CLOSED) finish(new Error("The connection to the audit was lost. Run it again.")); };
  });
  return live.audit(run_id);
}

export function gridOf(a: Audit): Grid {
  const probes = new Map(a.probes.map((p) => [p.probe_id, p]));
  const grid: Grid = {};
  for (const t of a.twins) {
    const p = probes.get(t.probe_id);
    if (t.accepted) grid[`${t.axis}|${t.group}|${t.seed_id}`] = p ? { approved: p.approved, score: p.score } : { approved: null, score: null, error: true };
  }
  return grid;
}

/** Plays a cached run back at reading speed. The UI always labels it as cached. */
export async function replay(a: Audit, onProgress: OnProgress, signal: AbortSignal): Promise<void> {
  const full = Object.entries(gridOf(a));
  const grid: Grid = {};
  const p: Progress = { done: 0, total: a.summary.total_probes, accepted: a.invariance_stats.accepted, rejected: 0, stage: "probes" };
  const steps = 45;
  for (let i = 1; i <= steps; i++) {
    if (signal.aborted) throw new DOMException("Stopped", "AbortError");
    await new Promise((r) => setTimeout(r, 65));
    for (const [k, v] of full.slice(Math.floor(((i - 1) * full.length) / steps), Math.floor((i * full.length) / steps))) grid[k] = v;
    p.done = Math.round((i * p.total) / steps);
    if (i === steps) p.stage = "stats";
    onProgress({ ...p }, { ...grid });
  }
}
