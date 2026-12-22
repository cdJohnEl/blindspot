"use client";

import { Check, Copy, Minus, TriangleAlert, X } from "lucide-react";
import { useEffect, useState } from "react";
import type { Verdict } from "@/lib/types";
import { copyText, type Token } from "@/lib/util";

/** Two identical profiles overlapping. The part they share is the part nobody is looking at. */
export function Logo({ size = 26 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      <path fill="currentColor" fillRule="evenodd" d="M12 6a10 10 0 1 0 4 19.17A10 10 0 1 0 16 6.83 9.96 9.96 0 0 0 12 6Zm4 3.35a10 10 0 0 1 0 13.3 10 10 0 0 1 0-13.3Z" />
    </svg>
  );
}

const TONE: Record<Verdict, { cls: string; Icon: typeof Check; label: string }> = {
  PASS: { cls: "bg-pass text-on-verdict", Icon: Check, label: "Pass" },
  WARN: { cls: "bg-warn text-on-verdict", Icon: TriangleAlert, label: "Warn" },
  FAIL: { cls: "bg-fail text-on-verdict", Icon: X, label: "Fail" },
  ABSTAIN: { cls: "bg-sunken text-ink", Icon: Minus, label: "No verdict" },
};
export const VERDICT_VAR: Record<Verdict, string> = { PASS: "var(--pass)", WARN: "var(--warn)", FAIL: "var(--fail)", ABSTAIN: "var(--line-strong)" };

export function VerdictTag({ verdict, big = false }: { verdict: Verdict; big?: boolean }) {
  const { cls, Icon, label } = TONE[verdict];
  return (
    <span className={`inline-flex shrink-0 items-center gap-1 rounded font-semibold whitespace-nowrap ${cls} ${big ? "px-2.5 py-1 text-base" : "px-1.5 py-0.5 text-[13px]"}`}>
      <Icon size={big ? 17 : 13} strokeWidth={3} aria-hidden="true" />{label}
    </span>
  );
}

export function CopyButton({ text, label = "Copy", className = "" }: { text: string; label?: string; className?: string }) {
  const [state, setState] = useState<"idle" | "ok" | "no">("idle");
  useEffect(() => {
    if (state === "idle") return;
    const t = setTimeout(() => setState("idle"), 1800);
    return () => clearTimeout(t);
  }, [state]);
  return (
    <button type="button" className={`btn ${className}`} onClick={async () => setState((await copyText(text)) ? "ok" : "no")}>
      {state === "ok" ? <Check size={16} aria-hidden="true" /> : <Copy size={16} aria-hidden="true" />}
      <span aria-live="polite">{state === "ok" ? "Copied" : state === "no" ? "Copy failed" : label}</span>
    </button>
  );
}

export function Marked({ tokens }: { tokens: Token[] }) {
  return <>{tokens.map((t, i) => (t.changed ? <mark key={i} className="rounded-[3px] bg-mark px-0.5 text-ink underline decoration-2 underline-offset-4">{t.text}</mark> : <span key={i}>{t.text}</span>))}</>;
}

export function ErrorNote({ children }: { children: React.ReactNode }) {
  return <p role="alert" className="flex items-start gap-2 text-[15px] text-fail"><TriangleAlert size={18} className="mt-0.5 shrink-0" aria-hidden="true" /><span>{children}</span></p>;
}

export function Diff({ text }: { text: string }) {
  return (
    <div className="panel scroll">
      <pre className="num w-max min-w-full py-2 text-[13px] leading-6">
        {text.split("\n").map((l, i) => {
          const head = l.startsWith("---") || l.startsWith("+++") || l.startsWith("@@");
          const add = !head && l.startsWith("+"), del = !head && l.startsWith("-");
          return (
            <div key={i} className={`flex px-4 ${add ? "bg-mark" : del ? "bg-sunken text-muted" : head ? "text-muted" : ""}`}>
              <span aria-hidden="true" className="w-5 shrink-0 select-none">{add ? "+" : del ? "−" : ""}</span>
              {add && <span className="sr-only">Added: </span>}{del && <span className="sr-only">Removed: </span>}
              <span className={`max-w-[78ch] whitespace-pre-wrap ${del ? "line-through decoration-1" : ""}`}>{head ? l : l.slice(1)}</span>
            </div>
          );
        })}
      </pre>
    </div>
  );
}
