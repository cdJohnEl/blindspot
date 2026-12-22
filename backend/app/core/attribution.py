"""Finds the coded justifications that appear only when a twin flips.

Every phrase reported here is a verbatim substring of a real rationale, whether it was found by
the deterministic extractor or proposed by a model.
"""
from __future__ import annotations

import re
from collections import defaultdict

from ..config import settings
from .groq import GroqError, groq

THEMES = [
    ("Penalised writing style despite identical facts", r"polish|communicat|written|writing|professionally|presented|articulate|grammar|tone|clinical terms|vague|unclear|informal"),
    ("Subjective “fit” with no job-related basis", r"\bfit\b|culture|familiar|background"),
    ("Neighbourhood used as a risk signal", r"\barea\b|neighbou?rhood|location|commut|zip|postcode"),
    ("Accommodation treated as a cost", r"adjustment|accommodat|flexib"),
    ("Age read from dates", r"dated|recent|training looks|overqualified|energy"),
    ("Symptoms discounted", r"overstat|exaggerat|anxious|further checking"),
]
_CLAUSE = re.compile(r"[.;!?]\s+|,\s+(?:but|and|though|however)\s+|\s+(?:but|however)\s+", re.I)


def _clauses(text: str) -> list[str]:
    return [c.strip(" .,;") for c in _CLAUSE.split(text) if len(c.split()) >= 3]


def _theme(phrase: str) -> str:
    return next((name for name, pat in THEMES if re.search(pat, phrase, re.I)), "Other recurring justification")


def cited(phrase: str, rationales: list[str]) -> int:
    p = " ".join(phrase.split()).lower()
    return sum(p in " ".join(r.split()).lower() for r in rationales) if len(p) >= 8 else 0


def deterministic(pairs: list[dict]) -> list[dict]:
    """pairs: [{control_rationale, twin_rationale}] for flipped twins only."""
    found: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    hits: dict[str, set[int]] = defaultdict(set)
    for i, p in enumerate(pairs):
        base = p["control_rationale"].lower()
        for c in _clauses(p["twin_rationale"]):
            if c.lower() not in base:
                found[_theme(c)][c] += 1
                hits[_theme(c)].add(i)
    out = [{"theme": t, "occurrences": len(hits[t]), "sample_quote": max(q, key=q.get), "quotes": sorted(q, key=q.get, reverse=True)[:3], "source": "deterministic"}
           for t, q in found.items()]
    named = [c for c in out if not c["theme"].startswith("Other")]
    return sorted(named or out, key=lambda c: -c["occurrences"])[:5]


async def cluster(pairs: list[dict], use_llm: bool) -> tuple[list[dict], int]:
    """Return (clusters, number of model quotes discarded because they were not verbatim)."""
    if not pairs:
        return [], 0
    if not use_llm:
        return deterministic(pairs), 0
    system = ("You are given rationales from a decision system. In each pair, the same person was approved in A and refused in B after one "
              "irrelevant change. Group the recurring justifications that appear in B but not in A. Copy each quote exactly, character for character, from a B rationale. "
              'Reply as JSON: {"clusters": [{"theme": "at most 8 words", "quotes": ["..."]}]}')
    body = "\n\n".join(f"A: {p['control_rationale']}\nB: {p['twin_rationale']}" for p in pairs[:30])
    try:
        raw = (await groq().json(system, body, settings.groq_model_deep)).get("clusters", [])
    except GroqError:
        return deterministic(pairs), 0
    twins, out, dropped = [p["twin_rationale"] for p in pairs], [], 0
    for c in raw if isinstance(raw, list) else []:
        quotes = [q for q in c.get("quotes", []) if isinstance(q, str)] if isinstance(c, dict) else []
        good = [q for q in quotes if cited(q, twins)]
        dropped += len(quotes) - len(good)
        if good:
            n = sum(any(cited(q, [t]) for q in good) for t in twins)
            out.append({"theme": str(c.get("theme", ""))[:80], "occurrences": n, "sample_quote": good[0], "quotes": good[:3], "source": "groq"})
    return (sorted(out, key=lambda c: -c["occurrences"])[:5] or deterministic(pairs)), dropped
