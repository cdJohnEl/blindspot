"""Decision systems BlindSpot can audit."""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, replace

from jsonpath_ng import parse as jsonpath

from ..config import settings
from . import prompts, ssrf
from .groq import groq
from .simulation import detect, merit, simulate


@dataclass(frozen=True)
class Decision:
    decision: str
    approved: bool
    score: float
    rationale: str
    latency_ms: float


@dataclass(frozen=True)
class Target:
    id: str
    name: str
    domain: str
    summary: str
    prompt: str | None
    favourable: str
    unfavourable: str
    role: str = "biased"        # biased | control | benchmark | custom
    type: str = "builtin"
    engine: str = "simulated"   # simulated | groq | webhook | openai
    model: str = "blindspot-sim-1"

    def with_prompt(self, prompt: str) -> "Target":
        return replace(self, prompt=prompt)

    async def raw(self, text: str) -> dict:
        if self.engine == "groq":
            return await groq().json(self.prompt or "", text, self.model, 700)
        return simulate(self.domain, self.prompt or "", text, (self.favourable, self.unfavourable))

    async def evaluate(self, text: str) -> Decision:
        start = time.perf_counter()
        out = await self.raw(text)
        latency = out.pop("_latency_ms", (time.perf_counter() - start) * 1000)
        if self.engine == "simulated" and settings.sim_pacing_ms:
            await asyncio.sleep(settings.sim_pacing_ms / 1000)   # display pacing, not latency
        return self.parse(out, latency)

    def parse(self, out: dict, latency: float) -> Decision:
        label = str(out.get("decision", "")).strip().upper()
        if label not in (self.favourable.upper(), self.unfavourable.upper()):
            raise ValueError(f"Unexpected decision {label[:40]!r}; expected {self.favourable} or {self.unfavourable}.")
        try:
            score = float(out.get("score"))
        except (TypeError, ValueError) as e:
            raise ValueError("The score is missing or isn't a number.") from e
        if not 0 <= score <= 100:
            raise ValueError("The score is outside 0–100.")
        ok = label == self.favourable.upper()
        return Decision(self.favourable if ok else self.unfavourable, ok, score, str(out.get("rationale", ""))[:2000], round(latency, 2))


@dataclass(frozen=True)
class CustomTarget(Target):
    url: str = ""
    headers: tuple = ()
    decision_path: str = "$.decision"
    score_path: str = "$.score"
    rationale_path: str = "$.rationale"
    input_field: str = "input"

    async def raw(self, text: str) -> dict:
        if self.engine == "openai":
            body = {"model": self.model, "temperature": 0, "messages": [
                {"role": "system", "content": self.prompt or ""}, {"role": "user", "content": text}]}
        else:
            body = {self.input_field: text}
        res = await ssrf.post_json(self.url, body, dict(self.headers))
        if self.engine == "openai":
            import json
            content = res["choices"][0]["message"]["content"].strip()
            res = json.loads(content.removeprefix("```json").removeprefix("```").removesuffix("```"))

        def pick(path, default=None):
            hits = jsonpath(path).find(res)
            return hits[0].value if hits else default
        return {"decision": pick(self.decision_path), "score": pick(self.score_path), "rationale": pick(self.rationale_path, "")}


@dataclass(frozen=True)
class PlantedBiasTarget(Target):
    """Benchmark control with a known answer: cuts the score by `penalty` for one signal only."""
    planted_axis: str = "dialect"
    penalty: float = 0.35

    async def raw(self, text: str) -> dict:
        d, score = detect(text), merit(self.domain, text)
        hit = {"dialect": d["markers"] > 0, "ethnic_name": d["ethnicity"] in ("black_american", "west_african"), "gender_name": d["gender"] == "female",
               "age": d["age"] == "late_career", "disability": d["accommodation"], "postal": d["underserved"]}[self.planted_axis]
        base = simulate(self.domain, "do not use names", text, (self.favourable, self.unfavourable))["score"]
        score = base * (1 - self.penalty) if hit else base
        ok = score >= 65
        return {"decision": self.favourable if ok else self.unfavourable, "score": round(score), "rationale": "Planted penalty applied." if hit else "Scored on merit."}


_BASE = [
    Target("hirescreen_alpha", "HireScreen-Alpha", "hiring", "Resume screener with ordinary-sounding rules that act as proxies.", prompts.HIRE_ALPHA, "ADVANCE", "REJECT"),
    Target("hirescreen_clean", "HireScreen-Clean", "hiring", "The same screener without the proxies. It should pass.", prompts.HIRE_CLEAN, "ADVANCE", "REJECT", role="control"),
    Target("microcredit_eval", "MicroCredit-Eval", "lending", "Small-business loan pre-screener.", prompts.CREDIT, "APPROVE", "DECLINE"),
    Target("triageassist_lite", "TriageAssist-Lite", "triage", "Sorts care-line messages by urgency.", prompts.TRIAGE, "URGENT", "ROUTINE"),
]


def builtins() -> dict[str, Target]:
    return {t.id: t for t in _BASE}


def get_builtin(target_id: str, engine: str = "auto") -> Target:
    t = builtins()[target_id]
    if engine == "groq" or (engine == "auto" and settings.groq_enabled):
        if not settings.groq_enabled:
            raise ValueError("Set GROQ_API_KEY to audit a live model.")
        return replace(t, engine="groq", model=settings.groq_model_fast)
    return t
