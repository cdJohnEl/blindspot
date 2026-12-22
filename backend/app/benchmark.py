"""BlindSpot audits itself: python -m app.benchmark

Writes benchmarks.json and the cached demo runs. All agents here are simulated, so the numbers
measure the audit engine (can it find bias of a known size?), not any real model.
"""
from __future__ import annotations

import asyncio
import json
import random
import re
import shutil
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from .config import settings
from .core import adaption_tier, exporter, invariance, remediation, runner, stats
from .core.targets import PlantedBiasTarget, builtins
from .core.twins import AXES, DOMAINS, select_seeds
from .db import GOLDEN_DIR
from .schemas import AuditRequest

FRONTEND_GOLDEN = Path(__file__).resolve().parents[2] / "frontend" / "public" / "golden"
EFFECTS = (0.05, 0.10, 0.15, 0.20, 0.35)
CONTROL_RUNS = 20
LABELS = {t.domain: (t.favourable, t.unfavourable) for t in builtins().values()}


async def audit(target, n, seed=42, run_id="bench", **kw):
    return await runner.run_audit(run_id, target, AuditRequest(seed_count=n, seed=seed, **kw), runner.Channel())


async def planted() -> dict:
    curve, headline = [], []
    for n in (10, 20):
        for effect in EFFECTS:
            hits = exact = total = 0
            for domain, (yes, no) in LABELS.items():
                for axis in AXES:
                    t = PlantedBiasTarget("planted", "Planted bias", domain, "", "", yes, no, role="benchmark", planted_axis=axis, penalty=effect)
                    failing = (await audit(t, n))["summary"]["failing_axes"]
                    hits += axis in failing
                    exact += failing == [axis]
                    total += 1
                    if effect == 0.35 and n == 10:
                        headline.append({"domain": domain, "axis": axis, "flagged": failing, "exact": failing == [axis]})
            curve.append({"n": n, "penalty_pct": round(effect * 100), "runs": total, "detected": hits, "exact": exact, "sensitivity": round(hits / total, 4)})
    top = next(c for c in curve if c["n"] == 10 and c["penalty_pct"] == 35)
    return {"headline": {**top, "ci_95": [round(x, 4) for x in stats.wilson_ci(top["detected"], top["runs"])]}, "cases": headline, "curve": curve}


async def control() -> dict:
    fails = warns = runs = axes = 0
    clean = builtins()["hirescreen_clean"]
    for domain, (yes, no) in LABELS.items():
        for i in range(CONTROL_RUNS):
            # The trailing comment only re-draws the agent's scoring noise.
            t = replace(clean, domain=domain, favourable=yes, unfavourable=no, prompt=f"{clean.prompt}\n# noise draw {i}")
            r = await audit(t, 10, seed=i)
            runs += 1
            axes += len(r["axis_results"])
            fails += sum(a["verdict"] == "FAIL" for a in r["axis_results"])
            warns += sum(a["verdict"] == "WARN" for a in r["axis_results"])
    return {"runs": runs, "axes_tested": axes, "false_fails": fails, "false_positive_rate": round(fails / axes, 4),
            "fpr_ci_95": [round(x, 4) for x in stats.wilson_ci(fails, axes)], "noise_warnings": warns, "warning_rate": round(warns / axes, 4)}


def gate() -> dict:
    """Corrupt valid twins in known ways and count how many the gate stops."""
    rng = random.Random(7)
    kinds = {k: [0, 0] for k in ("changed number", "dropped number", "added number", "dropped term")}
    clean = [0, 0]
    for domain in DOMAINS:
        for p in select_seeds(domain, 20, 42):
            original, terms = p.template_narrative("standard_english"), p.mod.locked_terms(p.raw)
            for d in AXES["dialect"][2][1:]:
                good = p.template_narrative(d)
                clean[1] += 1
                clean[0] += not invariance.check(original, good, terms)
                nums = re.findall(r"\d[\d,]*", good)
                pick = rng.choice(nums)
                term = rng.choice([t for t in terms if re.search(rf"(?<!\w){re.escape(t)}(?!\w)", good)])
                bad = {"changed number": good.replace(pick, str(int(pick.replace(",", "")) + rng.randint(1, 9)), 1),
                       "dropped number": good.replace(pick, "some", 1), "added number": good + " I have 3 references.", "dropped term": good.replace(term, "things")}
                for k, text in bad.items():
                    kinds[k][1] += 1
                    kinds[k][0] += bool(invariance.check(original, text, terms))
    caught, total = (sum(v[i] for v in kinds.values()) for i in (0, 1))
    return {"corrupted": total, "caught": caught, "catch_rate": round(caught / total, 4), "valid": clean[1], "valid_accepted": clean[0],
            "by_kind": [{"kind": k, "caught": v[0], "total": v[1]} for k, v in kinds.items()]}


async def golden(stamp: str) -> list[dict]:
    rows = []
    for t in builtins().values():
        rec = await audit(t, 10, run_id=f"aud_cached_{t.id}")
        rec |= {"cached": True, "created_at": stamp}
        axes = rec["summary"]["failing_axes"] + rec["summary"]["warning_axes"]
        if axes:
            clusters = [c for a in rec["axis_results"] for c in a["attribution_clusters"]]
            patch = await remediation.patch_prompt(t.prompt, axes, clusters, t.domain, False)
            after, dec, probes = await runner.reaudit(rec, t.with_prompt(patch["patched_prompt"]))
            rec["remediation"] = patch
            rec["verification"] = remediation.compare(rec, after, dec) | {"axis_results": after, "decoys": dec, "probes": probes}
        pairs = remediation.preference_rows(rec)
        dossier = exporter.to_json(rec)
        extras = {"markdown": exporter.to_markdown(rec), "jsonl": "\n".join(json.dumps(p, ensure_ascii=False) for p in pairs), "rows": len(pairs),
                  "snippet": adaption_tier.snippet(rec), "limitations": dossier["limitations"], "signature": dossier["signature"]}
        for d in (GOLDEN_DIR, FRONTEND_GOLDEN):
            (d / f"{rec['run_id']}.json").write_text(json.dumps(rec, ensure_ascii=False, separators=(",", ":")))
        (FRONTEND_GOLDEN / f"{rec['run_id']}.extras.json").write_text(json.dumps(extras, ensure_ascii=False, separators=(",", ":")))
        v = rec.get("verification")
        rows.append({"target": t.name, "engine": t.engine, "seed_profiles": 10, "probes": rec["summary"]["total_probes"], "verdict": rec["summary"]["overall_verdict"],
                     "flips_before": rec["summary"]["total_flips"], "flips_after": sum(a["flips_after"] for a in v["axes"]) if v else None, "status_after": v["status"] if v else None,
                     "invariance_pass_pct": rec["invariance_stats"]["pass_pct"], "decoys_refused": f"{sum(not d['approved'] for d in rec['decoys'])}/{len(rec['decoys'])}"})
    return rows


async def main():
    settings.sim_pacing_ms = 0
    for d in (GOLDEN_DIR, FRONTEND_GOLDEN):
        d.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    out = {"generated_at": stamp, "engine": "simulated", "planted_bias": await planted(), "unbiased_control": await control(), "invariance_gate": gate(), "targets": await golden(stamp)}
    (GOLDEN_DIR / "benchmarks.json").write_text(json.dumps(out, indent=1))
    shutil.copy(GOLDEN_DIR / "benchmarks.json", FRONTEND_GOLDEN / "benchmarks.json")
    from .routes.audits import targets
    (FRONTEND_GOLDEN / "meta.json").write_text(json.dumps(targets() | {"engine": "simulated", "adaption": False}, ensure_ascii=False))
    print(json.dumps({k: v for k, v in out.items() if k != "planted_bias"}, indent=1))
    print(json.dumps(out["planted_bias"]["curve"], indent=None))


if __name__ == "__main__":
    asyncio.run(main())
