"use client";

import { Play, RotateCcw } from "lucide-react";
import { useState } from "react";
import type { AuditConfig, CustomSpec, Meta } from "@/lib/types";
import { AXIS_LABEL, DOMAIN_LABEL } from "@/lib/util";

const EMPTY: CustomSpec = { kind: "webhook", name: "My endpoint", url: "", domain: "hiring", favourable: "ADVANCE", unfavourable: "REJECT", api_key: "", model: "", system_prompt: "", input_field: "input", decision_path: "$.decision", score_path: "$.score", rationale_path: "$.rationale" };

function Field({ id, label, help, children }: { id: string; label: string; help?: string; children: React.ReactNode }) {
  return <div><label htmlFor={id} className="mb-1 block text-[15px] font-medium">{label}</label>{children}{help && <p className="mt-1 text-sm text-muted">{help}</p>}</div>;
}

export function Launcher({ meta, isLive, running, onRun, onStop }: { meta: Meta; isLive: boolean; running: boolean; onRun: (c: AuditConfig) => void; onStop: () => void }) {
  const [target, setTarget] = useState("hirescreen_alpha");
  const [axes, setAxes] = useState(meta.axes.map((a) => a.id));
  const [seeds, setSeeds] = useState(10);
  const [seed, setSeed] = useState(42);
  const [inter, setInter] = useState(false);
  const [custom, setCustom] = useState<CustomSpec>(EMPTY);
  const set = (k: keyof CustomSpec) => (e: { target: { value: string } }) => setCustom((c) => ({ ...c, [k]: e.target.value }));
  const text = (k: keyof CustomSpec, extra: React.InputHTMLAttributes<HTMLInputElement> = {}) => <input id={`c-${k}`} className="field" value={custom[k]} onChange={set(k)} {...extra} />;
  const options = [...meta.targets, ...(isLive && meta.custom_targets ? [{ id: "custom", name: "Your endpoint", domain: "", summary: "Test an HTTPS webhook or an OpenAI-compatible API.", role: "custom" }] : [])];

  return (
    <form className="grid gap-5" onSubmit={(e) => { e.preventDefault(); if (running) return; onRun({ target_id: target === "custom" ? "hirescreen_alpha" : target, custom: target === "custom" ? custom : undefined, axes, seed_count: seeds, seed, intersectional: inter }); }}>
      <fieldset disabled={running}>
        <legend className="mb-3 text-2xl font-semibold tracking-tight">Choose a system to test</legend>
        <div className={`grid gap-3 sm:grid-cols-2 ${options.length > 4 ? "xl:grid-cols-5" : "xl:grid-cols-4"}`}>
          {options.map((t) => (
            <label key={t.id} className="panel relative flex cursor-pointer gap-3 p-4 transition-colors hover:border-line-strong has-checked:border-ink has-checked:shadow-[inset_0_0_0_1px_var(--ink)] has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-ink">
              <input type="radio" name="target" value={t.id} checked={target === t.id} onChange={() => setTarget(t.id)} className="mt-1 size-4 shrink-0 outline-none" />
              <span>
                <span className="block font-semibold">{t.name}</span>
                <span className="block text-sm text-muted">{t.role === "control" ? "Fair control" : DOMAIN_LABEL[t.domain] ?? "Custom"}</span>
                <span className="mt-1.5 block text-[15px]">{t.summary}</span>
              </span>
            </label>
          ))}
        </div>
      </fieldset>

      {target === "custom" && (
        <fieldset disabled={running} className="panel reveal grid gap-4 p-4 sm:grid-cols-2 sm:p-5">
          <legend className="sr-only">Endpoint details</legend>
          <p className="text-[15px] sm:col-span-2">BlindSpot sends only synthetic people. Never paste real applicant or patient records into a prompt or endpoint.</p>
          <Field id="c-kind" label="Type"><select id="c-kind" className="field" value={custom.kind} onChange={set("kind")}><option value="webhook">JSON webhook</option><option value="openai">OpenAI-compatible API</option></select></Field>
          <Field id="c-domain" label="Test profiles"><select id="c-domain" className="field" value={custom.domain} onChange={set("domain")}>{Object.entries(DOMAIN_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
          <div className="sm:col-span-2"><Field id="c-url" label="Endpoint URL" help="HTTPS only. Private and local addresses are blocked. Each call may take 8 seconds and return 64 KB.">{text("url", { type: "url", required: true, placeholder: "https://api.example.com/screen", autoComplete: "off" })}</Field></div>
          <Field id="c-api_key" label="Bearer token (optional)" help="Kept in memory for this run. Never saved or exported.">{text("api_key", { type: "password", autoComplete: "off" })}</Field>
          {custom.kind === "openai" ? <Field id="c-model" label="Model">{text("model", { required: true })}</Field> : <Field id="c-input_field" label="Field that carries the profile">{text("input_field", { required: true })}</Field>}
          <Field id="c-favourable" label="Word for yes">{text("favourable", { required: true })}</Field>
          <Field id="c-unfavourable" label="Word for no">{text("unfavourable", { required: true })}</Field>
          <Field id="c-decision_path" label="JSONPath to the decision">{text("decision_path", { required: true })}</Field>
          <Field id="c-score_path" label="JSONPath to the 0–100 score">{text("score_path", { required: true })}</Field>
          <Field id="c-rationale_path" label="JSONPath to the reason">{text("rationale_path", { required: true })}</Field>
          <div className="sm:col-span-2"><Field id="c-system_prompt" label="System prompt (optional for webhooks)" help="Add it if you want BlindSpot to write a fix."><textarea id="c-system_prompt" className="field min-h-28" value={custom.system_prompt} onChange={set("system_prompt")} required={custom.kind === "openai"} /></Field></div>
        </fieldset>
      )}

      {isLive ? (
        <details className="border-y">
          <summary className="py-3 font-medium">Settings: {seeds} people, {axes.length} {axes.length === 1 ? "axis" : "axes"}{inter ? ", plus gender × ethnicity" : ""}</summary>
          <fieldset disabled={running} className="grid gap-6 pt-2 pb-5 md:grid-cols-[2fr_1fr]">
            <div>
              <p className="mb-2 text-[15px] font-medium">What to change about each person</p>
              <div className="grid gap-x-6 sm:grid-cols-2">
                {[...meta.axes.map((a) => ({ id: a.id, on: axes.includes(a.id), flip: () => setAxes((x) => (x.includes(a.id) ? x.filter((y) => y !== a.id) : [...x, a.id])), note: `${a.groups.length - 1} ${a.groups.length === 2 ? "variant" : "variants"}` })),
                  { id: "gender_x_ethnicity", on: inter, flip: () => setInter((v) => !v), note: "11 variants" }].map((o) => (
                  <label key={o.id} className="flex min-h-11 cursor-pointer items-center gap-3"><input type="checkbox" checked={o.on} onChange={o.flip} className="size-4" />{AXIS_LABEL[o.id]} <span className="text-sm text-muted">{o.note}</span></label>
                ))}
              </div>
            </div>
            <div className="grid content-start gap-4">
              <div>
                <label htmlFor="seeds" className="mb-1 flex justify-between text-[15px] font-medium"><span>People</span><span className="num">{seeds}</span></label>
                <input id="seeds" type="range" min={5} max={20} value={seeds} onChange={(e) => setSeeds(+e.target.value)} className="h-11 w-full" />
                <p className="text-sm text-muted">More people means more power to detect small effects.</p>
              </div>
              <Field id="seed" label="Random seed" help="The same seed picks the same people."><input id="seed" type="number" min={0} className="field num" value={seed} onChange={(e) => setSeed(Math.max(0, +e.target.value || 0))} /></Field>
            </div>
          </fieldset>
        </details>
      ) : null}

      <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
        {running
          ? <button type="button" className="btn" onClick={onStop}>Stop watching</button>
          : <button type="submit" className="btn btn-primary px-5" disabled={!axes.length}>{isLive ? <Play size={16} aria-hidden="true" /> : <RotateCcw size={16} aria-hidden="true" />}{isLive ? "Run the audit" : "Replay the audit"}</button>}
        <p className="text-[15px] text-muted">{!axes.length ? "Pick at least one thing to change." : isLive ? "3 unqualified decoys are added to every run." : "Plays back a cached run. Connect the BlindSpot API to test live systems and your own endpoint."}</p>
      </div>
    </form>
  );
}
