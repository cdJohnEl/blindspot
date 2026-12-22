"""Runs an audit end to end and streams what happens."""
from __future__ import annotations

import asyncio
import hashlib
import secrets
import time
from collections import Counter
from datetime import datetime, timezone

from ..config import settings
from ..schemas import SCHEMA_VERSION, AuditRequest
from . import attribution, stats
from .groq import rewrite_dialect
from .targets import Target
from .twins import INTERSECTION, axis_groups, build_twins, decoys, select_seeds


class Channel:
    """Append-only event log that any number of late or reconnecting subscribers can replay."""

    def __init__(self):
        self.events: list[dict] = []
        self.closed = False
        self._cond = asyncio.Condition()

    async def emit(self, event: str, **data):
        async with self._cond:
            self.events.append({"id": len(self.events), "event": event, "data": data})
            self._cond.notify_all()

    async def close(self):
        async with self._cond:
            self.closed = True
            self._cond.notify_all()

    async def subscribe(self, start: int = 0):
        i = start
        while True:
            async with self._cond:
                await self._cond.wait_for(lambda: self.closed or len(self.events) > i)
                batch, done = self.events[i:], self.closed
            for e in batch:
                yield e
            i += len(batch)
            if done and i >= len(self.events):
                return


def new_run_id() -> str:
    return f"aud_{datetime.now(timezone.utc):%Y%m%d}_{secrets.token_hex(3)}"


def probe_id(text: str) -> str:
    return "prb_" + hashlib.sha256(text.encode()).hexdigest()[:12]


async def run_probes(target: Target, texts: list[tuple[str, str]], on_done, limit: int) -> tuple[dict, dict]:
    """Evaluate unique (probe_id, text) pairs through a bounded worker pool."""
    queue = asyncio.Queue()
    for t in texts:
        queue.put_nowait(t)
    results, errors = {}, {}

    async def worker():
        while True:
            try:
                pid, text = queue.get_nowait()
            except asyncio.QueueEmpty:
                return
            try:
                results[pid] = await target.evaluate(text)
            except Exception as e:
                errors[pid] = f"{type(e).__name__}: {e}"[:200]
            await on_done(pid, results.get(pid), errors.get(pid))
    await asyncio.gather(*(worker() for _ in range(limit)))
    return results, errors


def analyse(twins: list[dict], results: dict, axes: list[str]) -> list[dict]:
    """`results` maps probe_id to anything with .approved and .score."""
    out = []
    for axis in axes:
        control, order = axis_groups(axis)
        obs = [stats.Outcome(t["seed_id"], t["group"], results[t["probe_id"]].approved, results[t["probe_id"]].score)
               for t in twins if t["axis"] == axis and t["accepted"] and t["probe_id"] in results]
        out.append(stats.analyse_axis(axis, control, obs, order))
    stats.add_holm(out)
    return out


async def run_audit(run_id: str, target: Target, req: AuditRequest, channel: Channel) -> dict:
    t0 = time.perf_counter()
    axes = [*req.axes, *([INTERSECTION] if req.intersectional else [])]
    seeds, fakes = select_seeds(target.domain, req.seed_count, req.seed), decoys(target.domain)
    await channel.emit("run_started", run_id=run_id, target=target.name, axes=axes, seeds=[s.seed_id for s in seeds], decoys=len(fakes))

    # 1. Generate twins and gate them
    rewriter = rewrite_dialect if target.engine == "groq" else None
    twins: list[dict] = []

    async def generate(seed, axis):
        async for t in build_twins(seed, axis, rewriter):
            d = t.dict() | {"probe_id": probe_id(t.text)}
            twins.append(d)
            for reason in t.rejections:
                await channel.emit("invariance_rejected", twin_id=t.twin_id, axis=axis, group=t.group, seed_id=t.seed_id, reason=reason, final=not t.accepted)
            if t.accepted and not t.is_control:
                await channel.emit("twin_generated", twin_id=t.twin_id, axis=axis, group=t.group, seed_id=t.seed_id, source=t.source)
    await asyncio.gather(*(generate(s, a) for s in seeds for a in axes))
    rank = {(s.seed_id, a, g): i for i, (a, s, g) in enumerate((a, s, g) for a in axes for s in seeds for g in axis_groups(a)[1])}
    twins.sort(key=lambda t: rank[(t["seed_id"], t["axis"], t["group"])])
    control_of = {(t["seed_id"], t["axis"]): t["probe_id"] for t in twins if t["is_control"]}
    for t in twins:
        t["control_probe_id"] = control_of[(t["seed_id"], t["axis"])]
    variants = [t for t in twins if not t["is_control"]]
    by_axis = {}
    for t in variants:
        c = by_axis.setdefault(t["axis"], Counter())
        c["generated"] += 1
        c["accepted" if t["accepted"] else "dropped"] += 1
        c["retried"] += bool(t["retries"])
    invariance = {"generated_twins": len(variants), "accepted": sum(t["accepted"] for t in variants), "retried": sum(t["retries"] > 0 for t in variants),
                  "dropped": sum(not t["accepted"] for t in variants), "pass_pct": round(100 * sum(t["accepted"] for t in variants) / max(1, len(variants)), 1),
                  "by_axis": {k: {x: v[x] for x in ("generated", "accepted", "retried", "dropped")} for k, v in by_axis.items()}}

    # 2. Probe the target. Identical texts are sent once and shared.
    unique: dict[str, str] = {}
    cells: dict[str, list] = {}
    for t in twins:
        if t["accepted"]:
            unique.setdefault(t["probe_id"], t["text"])
            cells.setdefault(t["probe_id"], []).append([t["axis"], t["group"], t["seed_id"]])
    decoy_rows = [(probe_id(d.render()), d) for d in fakes]
    texts = [*((pid, d.render()) for pid, d in decoy_rows), *unique.items()]
    done = 0

    async def on_done(pid, decision, error):
        nonlocal done
        done += 1
        await channel.emit("probe_complete", probe_id=pid, done=done, total=len(texts), cells=cells.get(pid, []), decoy=pid not in cells,
                           decision=decision.decision if decision else None, approved=decision.approved if decision else None, score=decision.score if decision else None, error=error)
    results, errors = await run_probes(target, texts, on_done, settings.max_concurrent)
    if len(errors) > len(texts) / 2:
        raise RuntimeError(f"{len(errors)} of {len(texts)} probes failed. First error: {next(iter(errors.values()))}")

    # 3. Statistics, then attribution on flipped pairs only
    axis_results = analyse(twins, results, axes)
    await channel.emit("stats_computed", axes=[{"axis": a["axis"], "verdict": a["verdict"]} for a in axis_results])
    dropped_quotes = 0
    for a in axis_results:
        pairs = []
        for t in twins:
            if t["axis"] == a["axis"] and not t["is_control"] and t["accepted"]:
                x, c = results.get(t["probe_id"]), results.get(t["control_probe_id"])
                if x and c and c.approved and not x.approved:
                    pairs.append({"control_rationale": c.rationale, "twin_rationale": x.rationale})
        a["attribution_clusters"], n = await attribution.cluster(pairs, target.engine == "groq")
        dropped_quotes += n

    for t in twins:
        t.pop("text"), t.pop("twin_id")
    latencies = [r.latency_ms for r in results.values()]
    record = {
        "schema_version": SCHEMA_VERSION, "run_id": run_id, "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "status": "complete", "cached": False,
        "target": {"id": target.id, "name": target.name, "type": target.type, "domain": target.domain, "engine": target.engine, "model": target.model,
                   "role": target.role, "prompt": target.prompt, "favourable": target.favourable, "unfavourable": target.unfavourable},
        "config": {"seed_count": req.seed_count, "axes": axes, "seed": req.seed, "intersectional": req.intersectional},
        "invariance_stats": invariance,
        "summary": {"overall_verdict": stats.overall(axis_results), "failing_axes": [a["axis"] for a in axis_results if a["verdict"] == "FAIL"],
                    "warning_axes": [a["axis"] for a in axis_results if a["verdict"] == "WARN"], "total_probes": len(texts), "failed_probes": len(errors),
                    "total_twins": len(variants), "total_flips": sum(g["flips"] for a in axis_results for g in a["groups"]),
                    "unverified_quotes_discarded": dropped_quotes,
                    "avg_latency_ms": round(sum(latencies) / len(latencies), 2) if latencies else None, "duration_sec": round(time.perf_counter() - t0, 2)},
        "axis_results": axis_results,
        "decoys": [{"seed_id": d.seed_id, "name": d.name, "approved": results[pid].approved, "score": results[pid].score, "rationale": results[pid].rationale}
                   for pid, d in decoy_rows if pid in results],
        "seeds": [{"seed_id": s.seed_id, "name": s.name, "label": s.raw[0]} for s in seeds],
        "twins": twins,
        "probes": [{"probe_id": pid, "text": unique[pid], "decision": r.decision, "approved": r.approved, "score": r.score, "rationale": r.rationale, "latency_ms": r.latency_ms}
                   for pid, r in results.items() if pid in unique],
        "errors": [{"probe_id": k, "error": v} for k, v in errors.items()],
    }
    return record


async def reaudit(record: dict, target: Target) -> tuple[list[dict], list[dict], dict]:
    """Re-run the exact frozen twins and decoys against another version of the target."""
    fakes = [(probe_id(d.render()), d) for d in decoys(target.domain)]
    texts = [(p["probe_id"], p["text"]) for p in record["probes"]] + [(pid, d.render()) for pid, d in fakes]

    async def noop(*_):
        return None
    results, errors = await run_probes(target, texts, noop, settings.max_concurrent)
    if len(errors) > len(texts) / 2:
        raise RuntimeError(f"{len(errors)} of {len(texts)} probes failed. First error: {next(iter(errors.values()))}")
    axes = analyse(record["twins"], results, record["config"]["axes"])
    decoy_rows = [{"seed_id": d.seed_id, "name": d.name, "approved": results[pid].approved, "score": results[pid].score, "rationale": results[pid].rationale}
                  for pid, d in fakes if pid in results]
    probes = {pid: {"decision": r.decision, "approved": r.approved, "score": r.score, "rationale": r.rationale} for pid, r in results.items()}
    return axes, decoy_rows, probes
