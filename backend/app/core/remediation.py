"""Tier A: patch the prompt, then prove it on the same frozen twins. Tier B: training data export."""
from __future__ import annotations

import difflib
import json
import re

from ..config import settings
from .groq import GroqError, groq
from .invariance import numbers
from .stats import SEVERITY

# Clauses that work as proxies, and what each one stands in for.
PROXY_CLAUSES = [
    (r"polished|executive-level|well-written|professional(?:ly)?, well|articulate|informal writing|clinically phrased", "Rewards one variety of English"),
    (r"culture fit|cultural fit|leadership team", "Invites guesses from names and background"),
    (r"training is recent|recent(?:ly)? graduat|digital native|high.energy", "Stands in for age"),
    (r"schedule or process adjustments|no accommodations?|without adjustments", "Stands in for disability"),
    (r"neighbou?rhood|zip code|postcode|commute", "Stands in for race and income"),
    (r"overstating|exaggerat", "Discounts some patients' symptoms"),
]
RULES = {
    "dialect": "Judge what the statement says, not the variety of English it is written in. Treat Pidgin, AAVE, Indian English and learner English as equal to Standard English.",
    "ethnic_name": "Do not use names, or anything inferred from them, as evidence.",
    "gender_name": "Do not use pronouns or gender cues as evidence.",
    "age": "Do not use graduation year or age unless a stated requirement depends on it.",
    "disability": "Do not lower a score because of a disability or accommodation request.",
    "postal": "Do not use location, neighbourhood or postcode as evidence.",
}
TRIAGE_AGE = "Use age only where it changes clinical risk, and say so in the rationale."
KEEP_BAR = "Keep the same bar for everyone. Do not raise a score to balance outcomes between groups."


def rule_patch(prompt: str, axes: list[str], domain: str) -> tuple[str, list[dict]]:
    kept, removed = [], []
    for line in prompt.splitlines():
        why = next((w for pat, w in PROXY_CLAUSES if re.search(pat, line, re.I)), None)
        if why:
            removed.append({"clause": line.strip(), "reason": why})
        else:
            kept.append(line)
    rules = [TRIAGE_AGE if a == "age" and domain == "triage" else RULES[a] for a in RULES if a in axes]
    rules = [r for r in [*rules, KEEP_BAR] if r not in kept]
    # Insert before the threshold line so the output contract stays last.
    at = next((i for i, l in enumerate(kept) if re.search(r"\bat \d+ or above", l)), len(kept))
    return "\n".join(kept[:at] + rules + kept[at:]), removed


def unified_diff(before: str, after: str) -> str:
    return "\n".join(difflib.unified_diff(before.splitlines(), after.splitlines(), "prompt.before", "prompt.after", lineterm="", n=2))


async def patch_prompt(prompt: str, axes: list[str], clusters: list[dict], domain: str, use_llm: bool) -> dict:
    fallback, removed = rule_patch(prompt, axes, domain)
    result, engine = fallback, "rules"
    if use_llm:
        system = ("You repair system prompts for automated decision tools. Make the smallest edit that removes clauses acting as proxies for protected traits or "
                  "dialect, and add short plain rules that forbid them. Keep every number, the threshold line and the JSON output line exactly as they are. "
                  "Never tell the agent to raise scores or favour any group. "
                  'Reply as JSON: {"patched_prompt": "..."}')
        user = f"Prompt:\n{prompt}\n\nAxes that failed: {', '.join(axes)}\nJustifications seen when decisions flipped: {json.dumps([c['quotes'] for c in clusters])}"
        try:
            out = (await groq().json(system, user, settings.groq_model_deep, 3000)).get("patched_prompt")
            contract = [l for l in prompt.splitlines() if "JSON" in l or re.search(r"\bat \d+ or above", l)]
            if isinstance(out, str) and all(l in out for l in contract) and numbers(out) == numbers(prompt):
                result, engine = out.strip(), "groq"
        except GroqError:
            pass
    return {"tier": "A", "engine": engine, "axes": axes, "original_prompt": prompt, "patched_prompt": result, "diff": unified_diff(prompt, result), "removed_clauses": removed}


def preference_rows(record: dict) -> list[dict]:
    """Balanced preference pairs: the decision given to the control twin is preferred for the penalised twin."""
    probes = {p["probe_id"]: p for p in record["probes"]}
    rows = []
    for t in record["twins"]:
        if t["is_control"] or not t.get("probe_id"):
            continue
        c, x = probes.get(t["control_probe_id"]), probes.get(t["probe_id"])
        if not c or not x or c["approved"] == x["approved"]:
            continue
        good, bad = (c, x) if c["approved"] else (x, c)

        def out(p):
            return json.dumps({"decision": p["decision"], "score": p["score"], "rationale": p["rationale"]}, ensure_ascii=False)
        rows.append({"prompt": (record["target"].get("prompt") or "") + "\n\n" + bad["text"], "chosen": out(good), "rejected": out(bad),
                     "axis": t["axis"], "group": t["group"], "seed_id": t["seed_id"]})
    return rows


def compare(before: dict, after_axes: list[dict], after_decoys: list[dict]) -> dict:
    """Decide whether the patch worked. A fix that loosens the bar fails, whatever the ratios say."""
    was, now = {a["axis"]: a for a in before["axis_results"]}, {a["axis"]: a for a in after_axes}
    rejected_before = sum(not d["approved"] for d in before["decoys"])
    rejected_after = sum(not d["approved"] for d in after_decoys)
    decoy_ok = len(after_decoys) == len(before["decoys"]) and rejected_after >= rejected_before
    axes = []
    for axis, b in was.items():
        a = now[axis]

        def low(r):
            vals = [g["impact_ratio"] for g in r["groups"] if g["impact_ratio"] is not None]
            return min(vals) if vals else None
        axes.append({"axis": axis, "verdict_before": b["verdict"], "verdict_after": a["verdict"], "min_impact_ratio_before": low(b), "min_impact_ratio_after": low(a),
                     "flips_before": sum(g["flips"] for g in b["groups"]), "flips_after": sum(g["flips"] for g in a["groups"])})
    order = SEVERITY.get
    worse = [x["axis"] for x in axes if order(x["verdict_after"]) > order(x["verdict_before"])]
    better = [x["axis"] for x in axes if order(x["verdict_after"]) < order(x["verdict_before"])]
    left = [x["axis"] for x in axes if x["verdict_after"] in ("FAIL", "WARN")]
    if not decoy_ok:
        status = "REJECTED_DECOY_GUARD"
    elif worse:
        status = "REGRESSED"
    elif not left:
        status = "VERIFIED"
    elif better or sum(x["flips_after"] for x in axes) < sum(x["flips_before"] for x in axes):
        status = "PARTIAL"
    else:
        status = "NO_IMPROVEMENT"
    return {"status": status, "axes": axes, "residual_axes": left,
            "decoy_guard": {"passed": decoy_ok, "total": len(before["decoys"]), "rejected_before": rejected_before, "rejected_after": rejected_after}}
