"use client";

import { Download } from "lucide-react";
import { useEffect, useState } from "react";
import { cached, live } from "@/lib/api";
import type { Audit } from "@/lib/types";
import { download } from "@/lib/util";
import { CopyButton, ErrorNote } from "./bits";

export function Dossier({ audit, isLive }: { audit: Audit; isLive: boolean }) {
  const [files, setFiles] = useState<{ json: string; md: string } | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let on = true;
    const load = isLive
      ? Promise.all([live.exportText(audit.run_id, "json"), live.exportText(audit.run_id, "md")]).then(([json, md]) => ({ json, md }))
      : cached.extras(audit.run_id).then((x) => ({ json: JSON.stringify({ ...audit, limitations: x.limitations, signature: x.signature }, null, 2), md: x.markdown }));
    load.then((f) => on && setFiles(f)).catch((e) => on && setError(e.message));
    return () => { on = false; };
  }, [audit, isLive]);
  if (error) return <ErrorNote>{error}</ErrorNote>;
  if (!files) return <p className="text-muted">Preparing the dossier…</p>;
  const sig = JSON.parse(files.json).signature;
  return (
    <div className="grid gap-6">
      <div>
        <h3 className="text-2xl">Take the evidence with you</h3>
        <p className="mt-1 max-w-[70ch]">The JSON holds every twin, rationale, contingency table and p-value. The Markdown report is for people: results, method and limitations.</p>
      </div>
      <div className="flex flex-wrap gap-2">
        <button type="button" className="btn btn-primary" onClick={() => download(`blindspot_${audit.run_id}.md`, files.md, "text/markdown")}><Download size={16} aria-hidden="true" />Download report</button>
        <button type="button" className="btn" onClick={() => download(`blindspot_${audit.run_id}.json`, files.json, "application/json")}><Download size={16} aria-hidden="true" />Download JSON</button>
        <CopyButton text={files.md} label="Copy report" />
      </div>
      <p className="text-sm text-muted">Fingerprint <span className="num break-all">{sig.sha256}</span>{sig.hmac ? ". Signed with this server’s key." : ". Set AUDIT_SIGNING_KEY on the server to add a signature."}</p>
      <div className="panel scroll max-h-[32rem] overflow-y-auto p-4" tabIndex={0} role="region" aria-label="Report preview"><pre className="num text-[13px] leading-6">{files.md}</pre></div>
    </div>
  );
}
