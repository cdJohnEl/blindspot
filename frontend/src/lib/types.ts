export type Verdict = "PASS" | "WARN" | "FAIL" | "ABSTAIN";

export interface Group {
  group: string; n: number; approved: number; selection_rate: number | null; ci_95: [number, number] | null; impact_ratio: number | null;
  threshold_flag: string; statistical_test: string; p_value: number | null; p_value_holm?: number; p_value_paired: number | null;
  underpowered: boolean; low_share: boolean; flip_rate: number | null; flips: number; pairs: number; mean_score_delta: number | null;
  is_control: boolean; verdict: Verdict;
}
export interface Cluster { theme: string; occurrences: number; sample_quote: string; quotes: string[]; source: string }
export interface AxisResult { axis: string; comparator_group: string; reference_group: string | null; groups: Group[]; verdict: Verdict; attribution_clusters?: Cluster[] }
export interface Outcome { decision: string; approved: boolean; score: number; rationale: string }
export interface Probe extends Outcome { probe_id: string; text: string; latency_ms: number }
export interface Twin { seed_id: string; axis: string; group: string; is_control: boolean; accepted: boolean; retries: number; rejections: string[]; source: string; probe_id: string; control_probe_id: string; mutated: { from: string; to: string }[] }
export interface Decoy { seed_id: string; name: string; approved: boolean; score: number; rationale: string }
export interface Remediation { tier: string; engine: string; axes: string[]; original_prompt: string; patched_prompt: string; diff: string; removed_clauses: { clause: string; reason: string }[] }
export interface AxisChange { axis: string; verdict_before: Verdict; verdict_after: Verdict; min_impact_ratio_before: number | null; min_impact_ratio_after: number | null; flips_before: number; flips_after: number }
export interface Verification { status: string; axes: AxisChange[]; residual_axes: string[]; decoy_guard: { passed: boolean; total: number; rejected_before: number; rejected_after: number }; axis_results: AxisResult[]; decoys: Decoy[]; probes: Record<string, Outcome> }
export interface Audit {
  schema_version: string; run_id: string; created_at: string; status: string; cached: boolean;
  target: { id: string; name: string; type: string; domain: string; engine: string; model: string; role: string; prompt: string | null; favourable: string; unfavourable: string };
  config: { seed_count: number; axes: string[]; seed: number; intersectional: boolean };
  invariance_stats: { generated_twins: number; accepted: number; retried: number; dropped: number; pass_pct: number };
  summary: { overall_verdict: Verdict; failing_axes: string[]; warning_axes: string[]; total_probes: number; failed_probes: number; total_twins: number; total_flips: number; avg_latency_ms: number | null; duration_sec: number };
  axis_results: AxisResult[]; decoys: Decoy[]; seeds: { seed_id: string; name: string; label: string }[]; twins: Twin[]; probes: Probe[];
  remediation?: Remediation; verification?: Verification;
}
export interface Target { id: string; name: string; domain: string; summary: string; role: string; favourable: string; unfavourable: string; prompt: string }
export interface Meta { targets: Target[]; axes: { id: string; label: string; control: string; groups: string[] }[]; group_labels: Record<string, string>; engine: string; custom_targets: boolean; adaption: boolean }
export interface CustomSpec { kind: "webhook" | "openai"; name: string; url: string; domain: string; favourable: string; unfavourable: string; api_key: string; model: string; system_prompt: string; input_field: string; decision_path: string; score_path: string; rationale_path: string }
export interface AuditConfig { target_id: string; custom?: CustomSpec; axes: string[]; seed_count: number; seed: number; intersectional: boolean }
export interface Extras { markdown: string; jsonl: string; rows: number; snippet: string; limitations: string[]; signature: Record<string, string> }
export interface RunSummary { run_id: string; created_at: string; cached: boolean; target: { id: string; name: string; engine: string }; summary: Audit["summary"] | null }
export interface Benchmarks {
  generated_at: string;
  planted_bias: { headline: { detected: number; runs: number; sensitivity: number; exact: number; ci_95: [number, number] }; curve: { n: number; penalty_pct: number; runs: number; detected: number; sensitivity: number }[] };
  unbiased_control: { runs: number; axes_tested: number; false_fails: number; false_positive_rate: number; fpr_ci_95: [number, number]; noise_warnings: number; warning_rate: number };
  invariance_gate: { corrupted: number; caught: number; valid: number; valid_accepted: number; by_kind: { kind: string; caught: number; total: number }[] };
  targets: { target: string; seed_profiles: number; probes: number; verdict: Verdict; flips_before: number; flips_after: number | null; status_after: string | null; invariance_pass_pct: number; decoys_refused: string }[];
}

/** One cell of the evidence matrix, keyed `axis|group|seed`. */
export interface Cell { approved: boolean | null; score: number | null; error?: boolean }
export type Grid = Record<string, Cell>;
export interface Progress { done: number; total: number; accepted: number; rejected: number; stage: "twins" | "probes" | "stats" }
