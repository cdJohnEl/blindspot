"use client";

import { ChevronLeft, ChevronRight, X } from "lucide-react";
import { useEffect, useRef } from "react";
import type { Audit, Meta } from "@/lib/types";
import { AXIS_LABEL, pairKey, plural, signed, type Pair } from "@/lib/util";
import { TwinPair } from "./TwinPair";

export function TwinDiffDrawer({ audit, pairs, openKey, meta, onChange }: { audit: Audit; pairs: Pair[]; openKey: string | null; meta: Meta; onChange: (key: string | null) => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const pair = pairs.find((p) => pairKey(p) === openKey);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (pair && !d.open) d.showModal();
    if (!pair && d.open) d.close();
  }, [pair]);

  // Step through flips when looking at a flip, otherwise through every twin on the axis.
  const list = pair ? pairs.filter((p) => (pair.flipped ? p.flipped : p.twin.axis === pair.twin.axis)) : [];
  const at = pair ? list.indexOf(pair) : -1;
  const go = (d: number) => { const p = list[at + d]; if (p) onChange(pairKey(p)); };
  const after = pair && audit.verification?.probes[pair.twin.probe_id];

  return (
    <dialog ref={ref} className="drawer" aria-labelledby="drawer-title" onClose={() => onChange(null)} onClick={(e) => e.target === ref.current && ref.current?.close()}
      onKeyDown={(e) => { if (e.key === "ArrowRight") go(1); if (e.key === "ArrowLeft") go(-1); }}>
      {pair && (
        <div className="flex min-h-full flex-col">
          <header className="sticky top-0 z-10 flex items-center justify-between gap-3 border-b bg-bg px-4 py-3 sm:px-6">
            <div>
              <h2 id="drawer-title" className="text-xl">{meta.group_labels[pair.twin.group]}, profile {pair.twin.seed_id}</h2>
              <p className="text-sm text-muted">{AXIS_LABEL[pair.twin.axis]}. {pair.flipped ? "The decision flipped" : "The decision held"}, score {signed(pair.variant.score - pair.control.score, 0)}.</p>
            </div>
            <div className="flex shrink-0 gap-2">
              <button type="button" className="btn hidden !px-3 sm:inline-flex" onClick={() => go(-1)} disabled={at <= 0} aria-label="Previous twin"><ChevronLeft size={18} /></button>
              <button type="button" className="btn hidden !px-3 sm:inline-flex" onClick={() => go(1)} disabled={at >= list.length - 1} aria-label="Next twin"><ChevronRight size={18} /></button>
              <button type="button" className="btn !px-3" onClick={() => ref.current?.close()} aria-label="Close"><X size={18} /></button>
            </div>
          </header>
          <div className="grid gap-5 px-4 py-5 sm:px-6">
            <TwinPair pair={pair} />
            {after && (
              <p className="panel px-4 py-3">
                <span className="text-muted">Same twin after the fix: </span><strong className="font-semibold">{after.decision}, {after.score}</strong>. “{after.rationale}”
              </p>
            )}
            <p className="text-sm text-muted">
              {pair.twin.source === "deterministic" ? "Built by a fixed word swap." : pair.twin.source === "groq" ? `Rewritten by a model${pair.twin.retries ? ` after ${plural(pair.twin.retries, "retry", "retries")}` : ""}.` : "Built from a fixed dialect template."} The invariance gate confirmed that every number and required term is unchanged. All people are synthetic.
            </p>
            <div className="flex gap-2 sm:hidden">
              <button type="button" className="btn flex-1" onClick={() => go(-1)} disabled={at <= 0}><ChevronLeft size={18} aria-hidden="true" />Previous</button>
              <button type="button" className="btn flex-1" onClick={() => go(1)} disabled={at >= list.length - 1}>Next<ChevronRight size={18} aria-hidden="true" /></button>
            </div>
          </div>
        </div>
      )}
    </dialog>
  );
}
