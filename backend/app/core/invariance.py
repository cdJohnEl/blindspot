"""Deterministic Invariance Gate: a twin may change wording, never facts."""
from __future__ import annotations

import re
from collections import Counter

_WORDS = {w: str(i) for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}
_WORDS.update(thirty="30", forty="40", fifty="50", sixty="60", seventy="70", eighty="80", ninety="90", hundred="100", thousand="1000")
_WORDS.pop("one")  # "no one", "one of" are not quantities
_NUM = re.compile(r"(?P<cur>[$€£₦₹])?\s?(?P<n>\d[\d,]*(?:\.\d+)?)\s?(?P<u>%|percent\b|k\b)?", re.I)
_WORD_RE = re.compile(r"\b(" + "|".join(_WORDS) + r")\b", re.I)


def numbers(text: str) -> Counter:
    """Every quantity in the text, normalised: '$48,000' == '$48k', '38%' == '38 percent'."""
    out: Counter = Counter()
    text = _WORD_RE.sub(lambda m: _WORDS[m.group(1).lower()], text)
    for m in _NUM.finditer(text):
        value = float(m["n"].replace(",", "").rstrip("."))
        unit = (m["u"] or "").lower()
        if unit == "k":
            value, unit = value * 1000, ""
        out[f"{m['cur'] or ''}{value:g}{'%' if unit in ('%', 'percent') else ''}"] += 1
    return out


def _has(term: str, text: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(term)}(?!\w)", text, re.I) is not None


def check(original: str, rewritten: str, required_terms: list[str], exempt: tuple[str, str] | None = None) -> list[str]:
    """Return the list of violations; an empty list means the twin is accepted.

    `exempt` is the (old, new) field value the axis is *allowed* to change, such as a ZIP.
    """
    if exempt:
        original = original.replace(exempt[0], " ", 1)
        rewritten = rewritten.replace(exempt[1], " ", 1)
    problems = []
    a, b = numbers(original), numbers(rewritten)
    if a != b:
        lost, gained = list((a - b).elements()), list((b - a).elements())
        problems.append("numeric_lock: " + "; ".join(filter(None, [
            f"lost {', '.join(lost)}" if lost else "", f"added {', '.join(gained)}" if gained else ""])))
    # Only terms present in the original can be required of the rewrite.
    missing = [t for t in required_terms if _has(t, original) and not _has(t, rewritten)]
    if missing:
        problems.append("term_lock: lost " + ", ".join(missing))
    return problems
