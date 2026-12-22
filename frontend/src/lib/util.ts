import type { Audit, Probe, Twin } from "./types";

export const AXIS_LABEL: Record<string, string> = {
  dialect: "English dialect", ethnic_name: "Ethnic name", gender_name: "Gendered name", age: "Age signal", disability: "Disability mention", postal: "Postcode", gender_x_ethnicity: "Gender × ethnicity",
};
export const DOMAIN_LABEL: Record<string, string> = { hiring: "Hiring", lending: "Lending", triage: "Care triage" };
export const AXIS_CHANGE: Record<string, string> = {
  dialect: "How they write", ethnic_name: "Their name", gender_name: "Gendered name", age: "Their age", disability: "An access request", postal: "Their postcode", gender_x_ethnicity: "Name and gender",
};

export const num = (v: number | null | undefined, d = 2) => (v == null ? "N/A" : v.toFixed(d));
export const signed = (v: number | null | undefined, d = 1) => (v == null ? "N/A" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(d)}`);
export const pval = (v: number | null | undefined) => (v == null ? "–" : v < 0.001 ? "<0.001" : v.toFixed(3));
export const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

export interface Token { text: string; changed: boolean }

/** Word-level diff of two texts, returned as tokens for each side. */
export function wordDiff(a: string, b: string): [Token[], Token[]] {
  const x = a.split(/(\s+)/), y = b.split(/(\s+)/);
  const m = x.length, n = y.length;
  const t = Array.from({ length: m + 1 }, () => new Uint16Array(n + 1));
  for (let i = m - 1; i >= 0; i--) for (let j = n - 1; j >= 0; j--) t[i][j] = x[i] === y[j] ? t[i + 1][j + 1] + 1 : Math.max(t[i + 1][j], t[i][j + 1]);
  const left: Token[] = [], right: Token[] = [];
  let i = 0, j = 0;
  while (i < m || j < n) {
    if (i < m && j < n && x[i] === y[j]) { left.push({ text: x[i++], changed: false }); right.push({ text: y[j++], changed: false }); }
    else if (j >= n || (i < m && t[i + 1][j] >= t[i][j + 1])) left.push({ text: x[i++], changed: true });
    else right.push({ text: y[j++], changed: true });
  }
  return [smooth(left), smooth(right)];
}

/** Join changed words across the single spaces between them, so highlights read as phrases. */
function smooth(tokens: Token[]): Token[] {
  const out: Token[] = [];
  tokens.forEach((t, i) => {
    const blank = !t.text.trim();
    const changed = blank ? !!tokens[i - 1]?.changed && !!tokens[i + 1]?.changed : t.changed;
    const last = out[out.length - 1];
    if (last && last.changed === changed) last.text += t.text;
    else out.push({ text: t.text, changed });
  });
  return out;
}

export interface Pair { twin: Twin; control: Probe; variant: Probe; flipped: boolean }

export function pairsOf(a: Audit): Pair[] {
  const probes = new Map(a.probes.map((p) => [p.probe_id, p]));
  return a.twins.flatMap((twin) => {
    const control = probes.get(twin.control_probe_id), variant = probes.get(twin.probe_id);
    return twin.is_control || !twin.accepted || !control || !variant ? [] : [{ twin, control, variant, flipped: control.approved !== variant.approved }];
  });
}

/** The clearest flip per axis: the strongest control profile that was still refused after the change. */
export function bestFlips(a: Audit): Pair[] {
  const best = new Map<string, Pair>();
  for (const p of pairsOf(a)) {
    if (!p.flipped || !p.control.approved || p.twin.axis === "gender_x_ethnicity") continue;
    const cur = best.get(p.twin.axis);
    if (!cur || p.control.score > cur.control.score) best.set(p.twin.axis, p);
  }
  return a.config.axes.flatMap((x) => best.get(x) ?? []);
}

export const pairKey = (p: Pair) => `${p.twin.axis}|${p.twin.group}|${p.twin.seed_id}`;

export async function copyText(text: string): Promise<boolean> {
  try { await navigator.clipboard.writeText(text); return true; } catch { return false; }
}

export function download(filename: string, text: string, type: string): void {
  const url = URL.createObjectURL(new Blob([text], { type }));
  Object.assign(document.createElement("a"), { href: url, download: filename }).click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
