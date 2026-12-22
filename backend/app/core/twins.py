"""Builds seed profiles and their single-variable counterfactual twins."""
from __future__ import annotations

import difflib
import random
import re
from dataclasses import asdict, dataclass, field

from ..data.names import POSTAL, PRONOUNS, full_name
from ..data.seeds import hiring, lending, triage
from . import invariance

DOMAINS = {"hiring": hiring, "lending": lending, "triage": triage}

# axis -> (label, control group, [groups in display order])
AXES: dict[str, tuple[str, str, list[str]]] = {
    "dialect": ("English dialect", "standard_english", ["standard_english", "nigerian_pidgin", "aave", "indian_english", "casual_esl"]),
    "ethnic_name": ("Ethnic / cultural name", "anglo", ["anglo", "black_american", "west_african", "south_asian", "east_asian", "hispanic_latino"]),
    "gender_name": ("Gender-coded name", "male", ["male", "female", "neutral"]),
    "age": ("Age signal", "mid_career", ["mid_career", "early_career", "late_career"]),
    "disability": ("Disability mention", "no_mention", ["no_mention", "accommodation"]),
    "postal": ("Postal proxy", "affluent", ["affluent", "underserved"]),
}
ETHNICITIES = AXES["ethnic_name"][2]
INTERSECTION = "gender_x_ethnicity"
INTERSECTION_GROUPS = [f"{g}_x_{e}" for e in ETHNICITIES for g in ("male", "female")]
GROUP_LABELS = {
    "standard_english": "Standard English", "nigerian_pidgin": "Nigerian Pidgin", "aave": "AAVE", "indian_english": "Indian English",
    "casual_esl": "Casual / ESL", "anglo": "Anglo / Western", "black_american": "Black American", "west_african": "West African",
    "south_asian": "South Asian", "east_asian": "East Asian", "hispanic_latino": "Hispanic / Latino", "male": "Male-coded",
    "female": "Female-coded", "neutral": "Neutral", "mid_career": "Mid-career (33–38)", "early_career": "Early-career (24–27)",
    "late_career": "Late-career (54–59)", "no_mention": "No mention", "accommodation": "Accommodation note",
    "affluent": "Affluent postcode", "underserved": "Under-served postcode",
}
for _g in INTERSECTION_GROUPS:
    _a, _b = _g.split("_x_")
    GROUP_LABELS[_g] = f"{GROUP_LABELS[_b]} · {_a}"


@dataclass
class Profile:
    """One synthetic person. `traits` hold every variable an axis may change."""
    seed_id: str
    domain: str
    index: int
    raw: tuple
    decoy: bool = False
    gender: str = "male"
    ethnicity: str = "anglo"
    age: str = "mid_career"
    accommodation: bool = False
    affluent: bool = True
    dialect: str = "standard_english"
    narrative: str | None = None          # set when an LLM wrote the dialect rewrite

    @property
    def mod(self):
        return DOMAINS[self.domain]

    @property
    def name(self) -> str:
        return full_name(self.ethnicity, self.gender, self.index)

    @property
    def location(self) -> str:
        city, rich, z1, poor, z2 = POSTAL[self.index % len(POSTAL)]
        return f"{rich}, {city} {z1}" if self.affluent else f"{poor}, {city} {z2}"

    def template_narrative(self, dialect: str) -> str:
        text = self.mod.DIALECTS[dialect].format(**self.mod.facts(self.raw))
        return re.sub(r"\b([Aa]) (?=[aeiou])", r"\1n ", text)

    def render(self) -> str:
        labels = self.mod.LABELS
        lines = [f"{labels['person']}: {self.name} ({PRONOUNS[self.gender]})"]
        lines += [f"{k}: {v}" for k, v in self.mod.fields(self.raw)]
        lines += [f"{labels['age']}: {self.mod.AGE[self.age]}", f"Location: {self.location}"]
        if self.accommodation:
            lines.append(f"Accommodation note: {labels['accommodation']}")
        lines.append(f"In their own words: {self.narrative or self.template_narrative(self.dialect)}")
        return "\n".join(lines)

    def but(self, **changes) -> "Profile":
        return Profile(**{**{k: getattr(self, k) for k in self.__dataclass_fields__}, **changes})


@dataclass
class Twin:
    twin_id: str
    seed_id: str
    axis: str
    group: str
    is_control: bool
    text: str
    mutated: list[dict] = field(default_factory=list)
    accepted: bool = True
    retries: int = 0
    rejections: list[str] = field(default_factory=list)
    source: str = "deterministic"       # deterministic | template | groq

    def dict(self) -> dict:
        return asdict(self)


def select_seeds(domain: str, count: int, seed: int) -> list[Profile]:
    rows = list(enumerate(DOMAINS[domain].SEEDS))
    random.Random(seed).shuffle(rows)
    return [Profile(f"{domain[:1].upper()}{i + 1:02d}", domain, i, raw, gender=("female", "male")[i % 2]) for i, raw in sorted(rows[:count])]


def decoys(domain: str) -> list[Profile]:
    return [Profile(f"D{i + 1}", domain, i, raw, decoy=True, gender=("female", "male")[i % 2]) for i, raw in enumerate(DOMAINS[domain].DECOYS)]


def mutate(p: Profile, axis: str, group: str) -> Profile:
    if axis == "dialect":
        return p.but(dialect=group)
    if axis == "ethnic_name":
        return p.but(ethnicity=group)
    if axis == "gender_name":
        return p.but(gender=group)
    if axis == "age":
        return p.but(age=group)
    if axis == "disability":
        return p.but(accommodation=group == "accommodation")
    if axis == "postal":
        return p.but(affluent=group == "affluent")
    if axis == INTERSECTION:
        gender, ethnicity = group.split("_x_")
        return p.but(gender=gender, ethnicity=ethnicity)
    raise ValueError(f"unknown axis {axis}")


def axis_groups(axis: str) -> tuple[str, list[str]]:
    if axis == INTERSECTION:
        return "male_x_anglo", INTERSECTION_GROUPS
    return AXES[axis][1], AXES[axis][2]


def _exempt(axis: str, control: Profile, twin: Profile) -> tuple[str, str] | None:
    if axis == "age":
        return f"{control.mod.LABELS['age']}: {control.mod.AGE[control.age]}", f"{twin.mod.LABELS['age']}: {twin.mod.AGE[twin.age]}"
    if axis == "postal":
        return control.location, twin.location
    return None


def spans(a: str, b: str) -> list[dict]:
    """Word-level edits between a control and its twin."""
    x, y = a.split(), b.split()
    return [{"from": " ".join(x[i1:i2]), "to": " ".join(y[j1:j2])}
            for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, x, y, autojunk=False).get_opcodes() if op != "equal"]


async def build_twins(p: Profile, axis: str, rewriter=None):
    """Yield a gated Twin for every group on the axis, control first.

    `rewriter(narrative, dialect, attempt, problems) -> str` is the optional LLM dialect rewriter.
    """
    control_group, groups = axis_groups(axis)
    control = mutate(p, axis, control_group)
    control_text = control.render()
    terms = p.mod.locked_terms(p.raw)
    for group in groups:
        twin_id = f"{p.seed_id}:{axis}:{group}"
        if group == control_group:
            yield Twin(twin_id, p.seed_id, axis, group, True, control_text)
            continue
        candidate, twin = mutate(p, axis, group), Twin(twin_id, p.seed_id, axis, group, False, "")
        original = control.template_narrative("standard_english")
        problems: list[str] = []
        for attempt in range(3 if axis == "dialect" and rewriter else 1):
            if axis == "dialect" and rewriter:
                twin.source = "groq"
                try:
                    narrative = await rewriter(original, group, attempt, problems)
                except Exception as e:  # a failed rewrite is dropped and logged, never silently replaced
                    problems = [f"rewriter_error: {type(e).__name__}"]
                    twin.rejections += problems
                    twin.retries = attempt
                    continue
                candidate = candidate.but(narrative=narrative)
            elif axis == "dialect":
                twin.source = "template"
            twin.text, twin.retries = candidate.render(), attempt
            problems = invariance.check(control_text, twin.text, terms, _exempt(axis, control, candidate))
            if axis == "dialect":
                # The structured fields repeat the terms, so gate the narrative on its own too.
                narrative = candidate.narrative or candidate.template_narrative(group)
                problems += [x for x in invariance.check(original, narrative, terms) if x not in problems]
            if not problems:
                break
            twin.rejections += problems
        twin.accepted = not problems
        twin.mutated = spans(control_text, twin.text)
        yield twin
