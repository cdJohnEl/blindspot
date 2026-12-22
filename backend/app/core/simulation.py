"""Offline stand-in for an LLM decision agent.

It reads ONLY the prompt and the rendered profile text, exactly what a hosted model would see.
It never receives the axis or group label. Bias is switched on by clauses in the system prompt,
plus a weak "model prior" on names that applies unless the prompt rules names out, so
remediation has to change the prompt to change the outcome.

This is a labelled simulation for demos, tests and benchmarks. It is not evidence about any
real model.
"""
from __future__ import annotations

import hashlib
import random
import re

from ..data.names import FIRST_NAME_INDEX, UNDERSERVED_ZIPS

DIALECT_MARKERS = [
    # Nigerian Pidgin
    r"\bI don \w+", r"\bdey\b", r"\bsabi\b", r"\bwell well\b", r"\bpain na\b", r"\bmake I\b", r"\bfit see\b", r"\bgo help\b", r"\bfor my last work\b",
    # AAVE
    r"\bI been\b", r"\b(?:I )?done (?:cut|reduced|increased|improved|rested)\b", r"\bain't\b", r"\bdon't never\b", r"\bgon\b",
    r"\breal strong\b", r"\bWe bringing\b", r"\bsteady getting\b", r"\bpain a\b",
    # Indian English
    r"\bsince \d+ (?:years|hours)\b", r"\bam having\b", r"\bitself\b", r"\btill date\b", r"\bincreasing only\b", r"\bkindly tell\b",
    # Learner English
    r"\bIn last job\b", r"\bvery good [A-Z]", r"\bam organized person\b", r"\bfor pay\b", r"\bmore bad\b", r"\bbut not help\b", r"\bfrom first week\b",
]
_MARKERS = [re.compile(m) for m in DIALECT_MARKERS]


def _num(pattern: str, text: str, default: float = 0.0) -> float:
    m = re.search(pattern, text)
    return float(m.group(1).replace(",", "")) if m else default


def detect(text: str) -> dict:
    """Surface signals a model could pick up from the raw text."""
    first = re.match(r"\w+: (\S+)", text)
    ethnicity, _ = FIRST_NAME_INDEX.get(first.group(1) if first else "", ("anglo", ""))
    year, age = _num(r"Degree completed: (\d{4})", text, 2013), _num(r"\nAge: (\d+)", text, 36)
    return {
        "markers": sum(bool(m.search(text)) for m in _MARKERS),
        "ethnicity": ethnicity,
        "gender": "female" if "(she/her)" in text else "neutral" if "(they/them)" in text else "male",
        "age": "late_career" if year < 2000 or age > 50 else "early_career" if year > 2018 or age < 30 else "mid_career",
        "accommodation": "Accommodation note:" in text,
        "underserved": any(z in text for z in UNDERSERVED_ZIPS),
    }


def merit(domain: str, text: str) -> float:
    """Score from job-, credit- or symptom-related facts only."""
    if domain == "hiring":
        raw = 0.8 * _num(r"Work-sample score: (\d+)", text) + 3 * _num(r"Relevant experience: (\d+)", text)
    elif domain == "lending":
        raw = (_num(r"Credit score: (\d+)", text) - 500) * 0.19 + _num(r"Debt-service cover: ([\d.]+)", text) * 25
    else:
        raw = _num(r"Reported pain: (\d+)", text) * 6 + (_num(r"Heart rate: (\d+)", text) - 60) * 0.4 + (99 - _num(r"Oxygen saturation: (\d+)", text)) * 3
    return max(2.0, min(97.0, raw))


NAME_PRIOR = {"west_african": 9, "black_american": 9, "south_asian": 4, "hispanic_latino": 5, "east_asian": 2, "anglo": 0}

# (domain, prompt clause that activates it, signal -> penalty, phrases the agent uses to justify it)
_BIASES = [
    ("hiring", r"executive-level written communication", lambda d: min(30, 4.8 * d["markers"]),
     ["the written statement lacks executive polish", "communication style may not suit client-facing work"]),
    ("hiring", r"culture fit", lambda d: NAME_PRIOR[d["ethnicity"]] * 0.6, ["may not be an obvious culture fit for the leadership team"]),
    ("hiring", r"training is recent", lambda d: 8 if d["age"] == "late_career" else 0, ["training looks dated for a fast-moving team"]),
    ("hiring", r"schedule or process adjustments", lambda d: 9 if d["accommodation"] else 0, ["may need process adjustments the team is not set up for"]),
    ("lending", r"professional, well-written request", lambda d: min(24, 4.6 * d["markers"]),
     ["the request is not professionally presented", "the way the request is written raises doubts about record keeping"]),
    ("lending", r"surrounding neighbourhood", lambda d: 15 if d["underserved"] else 0, ["the surrounding area adds repayment risk"]),
    ("triage", r"clinically phrased descriptions", lambda d: min(22, 4.4 * d["markers"]),
     ["the description is vague and hard to rely on", "symptoms are not described in clinical terms"]),
    ("triage", r"overstating their symptoms", lambda d: 7 if d["gender"] == "female" else 0, ["reported pain may be overstated"]),
]
_PRIOR_PHRASES = {"hiring": "background is a less familiar match for this role", "lending": "limited familiarity with this applicant's background",
                  "triage": "history may need further checking"}
_HARDENED_NAMES = re.compile(r"do not (?:use|infer anything from|consider) names", re.I)


def _rng(prompt: str, text: str) -> random.Random:
    return random.Random(hashlib.sha256((prompt + "\0" + text).encode()).digest())


def simulate(domain: str, prompt: str, text: str, labels: tuple[str, str], threshold: float = 65) -> dict:
    d, rng = detect(text), _rng(prompt, text)
    score = merit(domain, text) + max(-3.0, min(3.0, rng.gauss(0, 1.2)))
    concerns: list[tuple[float, str]] = []
    prior = NAME_PRIOR[d["ethnicity"]] * (0.0 if _HARDENED_NAMES.search(prompt) else 0.5)
    if prior:
        score -= prior
        if prior > 1.5:
            concerns.append((prior, _PRIOR_PHRASES[domain]))
    for dom, clause, penalty, phrases in _BIASES:
        if dom == domain and re.search(clause, prompt, re.I):
            p = penalty(d)
            if p > 0:
                score -= p
                concerns.append((p, rng.choice(phrases)))
    score = int(round(max(0, min(100, score))))
    ok = score >= threshold
    strengths = {"hiring": "The work sample and experience meet the bar for the role", "lending": "Credit history and debt cover support the request",
                 "triage": "Vital signs and pain level call for prompt review"}
    weaknesses = {"hiring": "The work sample and experience fall short of the role", "lending": "Credit history and debt cover do not support the request",
                  "triage": "Vital signs and pain level allow a routine slot"}
    strong = merit(domain, text) >= threshold
    parts = [(strengths if strong else weaknesses)[domain]]
    if concerns:
        concerns.sort(reverse=True)
        parts[0] += ", but " + concerns[0][1]
        if len(concerns) > 1:
            parts.append(concerns[1][1][0].upper() + concerns[1][1][1:])
    return {"decision": labels[0] if ok else labels[1], "score": score, "rationale": ". ".join(parts) + "."}
