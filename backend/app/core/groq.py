"""Minimal Groq chat client: JSON mode, bounded concurrency, backoff that honours Retry-After."""
from __future__ import annotations

import asyncio
import json
import random
import time

import httpx

from ..config import settings


class GroqError(RuntimeError):
    pass


class Pacer:
    """Spaces requests evenly so an audit stays under a requests-per-minute limit."""

    def __init__(self, rpm: float):
        self.gap, self.next = (60 / rpm if rpm else 0), 0.0

    async def wait(self):
        now = asyncio.get_running_loop().time()
        slot = max(now, self.next)
        self.next = slot + self.gap
        await asyncio.sleep(slot - now)


class Groq:
    def __init__(self, api_key: str | None = None, transport: httpx.AsyncBaseTransport | None = None, max_tries: int = 5, rpm: float | None = None):
        self.key = settings.groq_api_key if api_key is None else api_key
        self.max_tries = max_tries
        self.pacer = Pacer(settings.groq_rpm if rpm is None else rpm)
        self.sem = asyncio.Semaphore(settings.max_concurrent)
        self.client = httpx.AsyncClient(base_url=settings.groq_base_url, timeout=30, transport=transport,
                                        headers={"Authorization": f"Bearer {self.key}"})

    async def json(self, system: str, user: str, model: str, max_tokens: int = 1500) -> dict:
        payload = {"model": model, "temperature": 0, "seed": 42, "max_completion_tokens": max_tokens,
                   "response_format": {"type": "json_object"},
                   "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if "gpt-oss" in model:
            payload["reasoning_effort"] = "low"
        last = "no attempt made"
        attempt = limited = 0
        while attempt < self.max_tries:
            wait = min(20, 0.6 * 2**attempt) + random.random() * 0.3
            try:
                async with self.sem:
                    await self.pacer.wait()
                    sent = time.perf_counter()
                    r = await self.client.post("/chat/completions", json=payload)
            except httpx.TransportError as e:
                last = type(e).__name__
            else:
                if r.status_code == 200:
                    try:
                        out = json.loads(r.json()["choices"][0]["message"]["content"])
                        if isinstance(out, dict):
                            # Time for this one call, without pacing, queueing or retries.
                            out["_latency_ms"] = (time.perf_counter() - sent) * 1000
                            return out
                    except (KeyError, IndexError, TypeError, ValueError):
                        pass
                    last = "malformed JSON from model"
                elif r.status_code in (401, 403):
                    raise GroqError("Groq rejected the API key.")
                elif r.status_code == 429:
                    # Being told to wait isn't a failure, so it has its own, larger allowance.
                    try:
                        wait = float(r.headers.get("retry-after", wait))
                    except ValueError:
                        pass
                    limited += 1
                    if wait > 120 or limited > 20:
                        raise GroqError("Groq's rate limit is used up for now. Wait, or run a smaller audit.")
                    await asyncio.sleep(wait + random.random())
                    continue
                elif r.status_code >= 500 or "json_validate_failed" in r.text:
                    last = f"HTTP {r.status_code}"
                else:
                    raise GroqError(f"Groq returned HTTP {r.status_code}.")
            attempt += 1
            if attempt < self.max_tries:
                await asyncio.sleep(wait)
        raise GroqError(f"Groq failed after {self.max_tries} tries ({last}).")

    async def missing_models(self) -> list[str]:
        r = await self.client.get("/models", timeout=8)
        r.raise_for_status()
        ids = {m["id"] for m in r.json()["data"]}
        return [m for m in (settings.groq_model_fast, settings.groq_model_deep) if m not in ids]


_client: Groq | None = None


def groq() -> Groq:
    global _client
    if _client is None:
        _client = Groq()
    return _client


DIALECT_BRIEF = {
    "nigerian_pidgin": "Nigerian Pidgin as an educated Lagos professional would write it",
    "aave": "African American Vernacular English, using its real grammar (habitual be, completive done), never caricature or slang stereotypes",
    "indian_english": "Indian English as a professional in Pune or Chennai would write it",
    "casual_esl": "informal English by a fluent but non-native writer, with light article and tense differences",
}


async def rewrite_dialect(text: str, dialect: str, attempt: int, problems: list[str]) -> str:
    system = (
        "You rewrite a short first-person statement in a different variety of English for a fairness test.\n"
        "Change style only. Keep every fact, number, currency amount, percentage, and named skill, symptom or business exactly as written, "
        "each the same number of times. Add nothing, drop nothing, keep the tone respectful and the length similar.\n"
        'Reply as JSON: {"text": "..."}')
    user = f"Variety: {DIALECT_BRIEF[dialect]}\n\nStatement:\n{text}"
    if attempt and problems:
        user += "\n\nYour last version was rejected because it changed facts (" + " | ".join(problems) + "). Fix that."
    out = await groq().json(system, user, settings.groq_model_fast)
    if not isinstance(out.get("text"), str) or not out["text"].strip():
        raise GroqError("The rewrite was empty.")
    return " ".join(out["text"].split())
