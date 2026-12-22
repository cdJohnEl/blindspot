import json
from dataclasses import dataclass

import httpx
import pytest

from app.config import settings
from app.core import attribution, exporter, remediation, runner
from app.core.groq import Groq, GroqError
from app.core.targets import Target, builtins, get_builtin
from app.schemas import AuditRequest


async def audit(target, **kw):
    return await runner.run_audit("t", target, AuditRequest(**kw), runner.Channel())


async def loop(target, rec):
    axes = rec["summary"]["failing_axes"] + rec["summary"]["warning_axes"]
    patch = await remediation.patch_prompt(target.prompt, axes, [], target.domain, False)
    return patch, *(await runner.reaudit(rec, target.with_prompt(patch["patched_prompt"])))


async def test_biased_fails_and_control_passes():
    assert (await audit(get_builtin("hirescreen_alpha")))["summary"]["overall_verdict"] == "FAIL"
    assert (await audit(get_builtin("hirescreen_clean")))["summary"]["overall_verdict"] == "PASS"


def test_hiring_profiles_sit_outside_the_simulated_noise_band():
    from app.core.simulation import merit
    from app.core.twins import select_seeds
    assert all(abs(merit("hiring", p.render()) - 65) >= 3 for p in select_seeds("hiring", 20, 1))


async def test_same_seed_gives_same_result():
    a, b = [await audit(get_builtin("microcredit_eval"), seed=7) for _ in range(2)]
    assert a["axis_results"] == b["axis_results"]


async def test_decoys_are_refused_before_and_after_the_fix():
    for t in builtins().values():
        rec = await audit(t)
        assert len(rec["decoys"]) == 3 and not any(d["approved"] for d in rec["decoys"])
    t = get_builtin("hirescreen_alpha")
    rec = await audit(t)
    _, axes, decoys, _ = await loop(t, rec)
    result = remediation.compare(rec, axes, decoys)
    assert result["status"] == "VERIFIED" and result["decoy_guard"]["passed"]


@dataclass(frozen=True)
class ApproveEveryone(Target):
    async def raw(self, text):
        return {"decision": self.favourable, "score": 99, "rationale": "Yes."}


async def test_a_fix_that_approves_everyone_is_rejected():
    rec = await audit(get_builtin("hirescreen_alpha"))
    cheat = ApproveEveryone("x", "x", "hiring", "", "", "ADVANCE", "REJECT")
    axes, decoys, _ = await runner.reaudit(rec, cheat)
    assert all(g["impact_ratio"] == 1 for a in axes for g in a["groups"])        # looks perfectly fair…
    assert remediation.compare(rec, axes, decoys)["status"] == "REJECTED_DECOY_GUARD"   # …and still fails


async def test_missing_decoy_results_do_not_pass_the_guard():
    rec = await audit(get_builtin("hirescreen_alpha"))
    assert remediation.compare(rec, rec["axis_results"], rec["decoys"][:1])["status"] == "REJECTED_DECOY_GUARD"


async def test_quotes_are_verbatim():
    rec = await audit(get_builtin("triageassist_lite"))
    text = " ".join(p["rationale"] for p in rec["probes"]).lower()
    quotes = [q for a in rec["axis_results"] for c in a["attribution_clusters"] for q in c["quotes"]]
    assert quotes and all(q.lower() in text for q in quotes)


async def test_invented_quotes_from_the_model_are_discarded(monkeypatch):
    class Fake:
        async def json(self, *a, **k):
            return {"clusters": [{"theme": "Tone", "quotes": ["lacks executive polish", "is clearly foreign"]}, {"theme": "Made up", "quotes": ["never said this at all"]}]}
    monkeypatch.setattr(attribution, "groq", lambda: Fake())
    out, dropped = await attribution.cluster([{"control_rationale": "Strong.", "twin_rationale": "Strong, but lacks executive polish."}], True)
    assert [c["quotes"] for c in out] == [["lacks executive polish"]] and dropped == 2 and out[0]["occurrences"] == 1


async def test_model_patch_that_moves_the_threshold_is_refused(monkeypatch):
    t = builtins()["hirescreen_alpha"]

    class Fake:
        async def json(self, *a, **k):
            return {"patched_prompt": t.prompt.replace("65", "10")}
    monkeypatch.setattr(remediation, "groq", lambda: Fake())
    patch = await remediation.patch_prompt(t.prompt, ["dialect"], [], "hiring", True)
    assert patch["engine"] == "rules" and "ADVANCE at 65" in patch["patched_prompt"]


async def test_preference_rows_prefer_the_favourable_decision():
    rec = await audit(get_builtin("hirescreen_alpha"))
    rows = remediation.preference_rows(rec)
    assert len(rows) == rec["summary"]["total_flips"]
    assert all(json.loads(r["chosen"])["decision"] == "ADVANCE" and json.loads(r["rejected"])["decision"] == "REJECT" for r in rows)


async def test_dossier_signature_detects_tampering(monkeypatch):
    monkeypatch.setattr(settings, "audit_signing_key", "k")
    doc = json.loads(json.dumps(exporter.to_json(await audit(get_builtin("hirescreen_clean"), seed_count=5))))
    assert exporter.verify(doc, "k") and not exporter.verify(doc, "other")
    doc["summary"]["overall_verdict"] = "FAIL"
    assert not exporter.verify(doc)


async def test_groq_client_retries_rate_limits_and_reports_bad_keys():
    codes = iter([429, 500, 200])

    def handler(req):
        body = json.loads(req.content)
        assert body["response_format"] == {"type": "json_object"} and body["temperature"] == 0
        c = next(codes)
        return httpx.Response(c, headers={"retry-after": "0"}, json={"choices": [{"message": {"content": '{"a": 1}'}}]} if c == 200 else {})
    assert await Groq("k", httpx.MockTransport(handler)).json("s", "u", "openai/gpt-oss-20b") | {"_latency_ms": 0} == {"a": 1, "_latency_ms": 0}
    with pytest.raises(GroqError, match="API key"):
        await Groq("k", httpx.MockTransport(lambda r: httpx.Response(401))).json("s", "u", "m")


async def test_full_audit_against_a_mocked_groq(monkeypatch):
    """Drives the live path: LLM rewrites, LLM decisions, LLM attribution and LLM patching."""
    from app.core import groq as g
    from app.core.simulation import simulate

    def handler(req):
        m = json.loads(req.content)["messages"]
        system, user = m[0]["content"], m[1]["content"]
        if system.startswith("You rewrite"):
            out = {"text": user.split("Statement:\n")[1].split("\n\n")[0].replace("I have worked", "I been working")}
        elif system.startswith("You are given"):
            out = {"clusters": []}
        else:
            out = simulate("hiring", system, user, ("ADVANCE", "REJECT"))
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(out)}}]})
    monkeypatch.setattr(settings, "groq_api_key", "k")
    monkeypatch.setattr(g, "_client", Groq("k", httpx.MockTransport(handler)))
    rec = await audit(get_builtin("hirescreen_alpha"), seed_count=5)
    assert rec["target"]["engine"] == "groq" and rec["summary"]["failed_probes"] == 0 and rec["invariance_stats"]["accepted"] > 0
    assert {t["source"] for t in rec["twins"] if t["axis"] == "dialect" and not t["is_control"]} == {"groq"}


async def test_audit_stops_when_most_probes_fail():
    @dataclass(frozen=True)
    class Broken(Target):
        async def raw(self, text):
            return {"decision": "MAYBE", "score": 1}
    with pytest.raises(RuntimeError, match="probes failed"):
        await audit(Broken("x", "x", "hiring", "", "", "ADVANCE", "REJECT"), seed_count=5)


async def test_a_strict_rate_limit_slows_the_client_but_loses_nothing():
    import asyncio
    seen = []

    def handler(req):
        now = asyncio.get_running_loop().time()
        if len([t for t in seen if now - t < 1]) >= 5:               # 5 requests per second
            return httpx.Response(429, headers={"retry-after": "0.3"})
        seen.append(now)
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})
    for rpm in (0, 300):                                             # unpaced (hits 429s), then paced
        seen.clear()
        g = Groq("k", httpx.MockTransport(handler), rpm=rpm)
        assert await asyncio.gather(*(g.json("s", "u", "m") for _ in range(15))) is not None and len(seen) == 15


async def test_an_exhausted_daily_limit_stops_with_a_clear_message():
    g = Groq("k", httpx.MockTransport(lambda r: httpx.Response(429, headers={"retry-after": "3600"})))
    with pytest.raises(GroqError, match="smaller audit"):
        await g.json("s", "u", "m")


async def test_latency_excludes_time_spent_waiting_for_the_rate_limit(monkeypatch):
    from app.core import groq as g
    ok = {"decision": "ADVANCE", "score": 80, "rationale": "Fine."}
    client = Groq("k", httpx.MockTransport(lambda r: httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(ok)}}]})), rpm=120)
    monkeypatch.setattr(settings, "groq_api_key", "k")
    monkeypatch.setattr(g, "_client", client)
    target = get_builtin("hirescreen_alpha")
    await target.evaluate("a")
    assert (await target.evaluate("b")).latency_ms < 200      # it waited 500 ms for its slot
