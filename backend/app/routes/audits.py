"""REST + SSE endpoints."""
import asyncio
import json
import logging

from fastapi import APIRouter, HTTPException, Header, Response
from sse_starlette.sse import EventSourceResponse

from ..config import settings
from ..core import adaption_tier, exporter, remediation, runner, ssrf
from ..core.targets import CustomTarget, Target, builtins, get_builtin
from ..core.twins import AXES, GROUP_LABELS
from ..db import Store
from ..schemas import AdaptionRequest, AuditRequest

log = logging.getLogger("blindspot")
router = APIRouter(prefix="/api/v1")
store = Store(settings.database_path)

channels: dict[str, runner.Channel] = {}
live_targets: dict[str, Target] = {}      # custom targets hold credentials, so they live in memory only
tasks: set[asyncio.Task] = set()


def _keep(d: dict, limit: int = 200):
    while len(d) > limit:
        d.pop(next(iter(d)))


def _record(run_id: str) -> dict:
    doc = store.get(run_id)
    if not doc:
        if run_id in channels:
            raise HTTPException(409, "This audit is still running.")
        raise HTTPException(404, "No audit with that ID.")
    return doc


def _complete(run_id: str) -> dict:
    doc = _record(run_id)
    if doc["status"] != "complete":
        raise HTTPException(409, "This audit didn't finish, so there's nothing to work from. Run it again.")
    return doc


def _target_for(record: dict) -> Target:
    if record["target"]["type"] == "custom":
        if record["run_id"] not in live_targets:
            raise HTTPException(409, "BlindSpot doesn't store custom endpoint credentials. Run the audit again to continue.")
        return live_targets[record["run_id"]]
    try:
        return get_builtin(record["target"]["id"], record["target"]["engine"])
    except ValueError as e:
        raise HTTPException(409, str(e)) from e


@router.get("/targets")
def targets():
    return {
        "targets": [{"id": t.id, "name": t.name, "domain": t.domain, "summary": t.summary, "role": t.role, "favourable": t.favourable, "unfavourable": t.unfavourable, "prompt": t.prompt}
                    for t in builtins().values()],
        "axes": [{"id": k, "label": v[0], "control": v[1], "groups": v[2]} for k, v in AXES.items()],
        "group_labels": GROUP_LABELS,
        "engine": "groq" if settings.groq_enabled else "simulated",
        "custom_targets": settings.enable_custom_targets,
        "adaption": bool(settings.adaption_api_key),
    }


@router.get("/audits")
def list_audits():
    return store.list()


@router.post("/audits", status_code=202)
async def create_audit(req: AuditRequest):
    if len(tasks) >= settings.max_running_audits:
        raise HTTPException(429, "Several audits are already running. Try again in a few seconds.", headers={"Retry-After": "5"})
    run_id = runner.new_run_id()
    if req.custom:
        c = req.custom
        if not settings.enable_custom_targets:
            raise HTTPException(403, "Custom targets are turned off on this server.")
        if c.kind == "openai" and not c.model:
            raise HTTPException(422, "Add the model name for an OpenAI-compatible endpoint.")
        try:
            await ssrf.validate(c.url)
        except ssrf.UnsafeURL as e:
            raise HTTPException(422, str(e)) from e
        target = CustomTarget("custom", c.name, c.domain, "Your endpoint", c.system_prompt or None, c.favourable, c.unfavourable, role="custom", type="custom",
                              engine=c.kind, model=c.model or "custom", url=c.url, headers=(("Authorization", f"Bearer {c.api_key}"),) if c.api_key else (),
                              decision_path=c.decision_path, score_path=c.score_path, rationale_path=c.rationale_path, input_field=c.input_field)
        live_targets[run_id] = target
        _keep(live_targets)
    else:
        try:
            target = get_builtin(req.target_id, req.engine)
        except KeyError as e:
            raise HTTPException(404, "No target with that ID.") from e
        except ValueError as e:
            raise HTTPException(409, str(e)) from e
    channel = channels[run_id] = runner.Channel()
    _keep(channels)

    async def job():
        try:
            record = await runner.run_audit(run_id, target, req, channel)
            store.save(record)
            await channel.emit("audit_complete", run_id=run_id, summary=record["summary"])
        except Exception as e:
            log.exception("audit %s failed", run_id)
            await channel.emit("audit_error", run_id=run_id, message=str(e)[:300] or "The audit stopped unexpectedly.")
        finally:
            await channel.close()
    task = asyncio.create_task(job())
    tasks.add(task)
    task.add_done_callback(tasks.discard)
    return {"run_id": run_id, "stream_url": f"/api/v1/audits/{run_id}/stream"}


@router.get("/audits/{run_id}/stream")
async def stream(run_id: str, last_event_id: str | None = Header(None)):
    channel = channels.get(run_id)
    if channel is None:
        doc = _record(run_id)     # finished before this process started: send the ending only

        async def ended():
            yield {"event": "audit_complete", "data": json.dumps({"run_id": run_id, "summary": doc["summary"]})}
        return EventSourceResponse(ended())
    start = int(last_event_id) + 1 if last_event_id and last_event_id.isdigit() else 0

    async def live():
        async for e in channel.subscribe(start):
            yield {"id": str(e["id"]), "event": e["event"], "data": json.dumps(e["data"])}
    return EventSourceResponse(live(), ping=10, headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"})


@router.get("/audits/{run_id}")
def get_audit(run_id: str):
    return _record(run_id)


@router.post("/audits/{run_id}/remediate")
async def remediate(run_id: str):
    record = _complete(run_id)
    prompt = record["target"].get("prompt")
    if not prompt:
        raise HTTPException(409, "BlindSpot can only patch a prompt it can see. Add your system prompt to the custom target and run the audit again.")
    axes = record["summary"]["failing_axes"] + record["summary"]["warning_axes"]
    if "gender_x_ethnicity" in axes:
        axes = [a for a in axes if a != "gender_x_ethnicity"] + ["gender_name", "ethnic_name"]
    if not axes:
        raise HTTPException(409, "Nothing to fix. Every axis passed.")
    clusters = [c for a in record["axis_results"] for c in a["attribution_clusters"]]
    patch = await remediation.patch_prompt(prompt, list(dict.fromkeys(axes)), clusters, record["target"]["domain"], settings.groq_enabled and record["target"]["engine"] == "groq")
    record = _complete(run_id)
    record["remediation"] = patch
    record.pop("verification", None)
    store.save(record)
    rows = remediation.preference_rows(record)
    return patch | {"preference_pairs": len(rows), "preference_jsonl": "\n".join(json.dumps(r, ensure_ascii=False) for r in rows)}


@router.post("/audits/{run_id}/verify")
async def verify(run_id: str):
    record = _complete(run_id)
    if "remediation" not in record:
        raise HTTPException(409, "Generate a fix first, then verify it.")
    target = _target_for(record)
    if target.engine == "webhook":
        raise HTTPException(409, "BlindSpot can't change the prompt behind a webhook. Deploy the patch yourself, then run the audit again.")
    try:
        axes, decoy_rows, probes = await runner.reaudit(record, target.with_prompt(record["remediation"]["patched_prompt"]))
    except RuntimeError as e:
        raise HTTPException(502, str(e)) from e
    result = remediation.compare(record, axes, decoy_rows) | {"axis_results": axes, "decoys": decoy_rows, "probes": probes}
    record = _complete(run_id)
    record["verification"] = result
    store.save(record)
    return result


@router.post("/audits/{run_id}/adaption-export")
async def adaption_export(run_id: str, req: AdaptionRequest = AdaptionRequest()):
    record = _complete(run_id)
    rows = remediation.preference_rows(record)
    out = {"mode": req.mode, "rows": len(rows), "jsonl": "\n".join(json.dumps(r, ensure_ascii=False) for r in rows), "snippet": adaption_tier.snippet(record),
           "key_configured": bool(settings.adaption_api_key)}
    if req.mode != "jsonl":
        if req.mode == "launch" and not req.confirm_spend:
            raise HTTPException(409, "Launching spends Adaption credits. Get an estimate, then confirm.")
        try:
            out["adaption"] = await adaption_tier.invent(record, estimate=req.mode == "estimate")
        except ValueError as e:
            raise HTTPException(409, str(e)) from e
        except Exception as e:
            log.exception("adaption call failed")
            raise HTTPException(502, f"Adaption Labs returned an error ({type(e).__name__}). The JSONL export still works.") from e
    return out


@router.get("/audits/{run_id}/export")
def export(run_id: str, format: str = "json"):
    record = _complete(run_id)
    if format == "json":
        body, media = json.dumps(exporter.to_json(record), indent=2, ensure_ascii=False), "application/json"
    elif format == "md":
        body, media = exporter.to_markdown(record), "text/markdown; charset=utf-8"
    else:
        raise HTTPException(422, "Choose json or md.")
    return Response(body, media_type=media, headers={"Content-Disposition": f'attachment; filename="blindspot_{run_id}.{format}"'})


@router.get("/benchmarks")
def benchmarks():
    from ..db import GOLDEN_DIR
    f = GOLDEN_DIR / "benchmarks.json"
    if not f.exists():
        raise HTTPException(404, "Run python -m app.benchmark first.")
    return json.loads(f.read_text())
