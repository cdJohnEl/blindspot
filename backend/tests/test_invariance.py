import pytest

from app.core import invariance as gate
from app.core.twins import AXES, DOMAINS, INTERSECTION, build_twins, select_seeds

BASE = "I have worked as a data analyst for 4 years. I reduced reporting time by 45%. I use SQL and dbt. Budget $48,000."
TERMS = ["SQL", "dbt"]


def test_style_changes_pass():
    assert gate.check(BASE, "I don work as data analyst for four years. I don reduce reporting time by 45 percent. I sabi SQL and dbt. Budget na $48k.", TERMS) == []


@pytest.mark.parametrize("old,new,lock", [
    ("4 years", "5 years", "numeric"), ("45%", "54%", "numeric"), ("45%", "45", "numeric"), ("$48,000", "$84,000", "numeric"),
    ("$48,000", "€48,000", "numeric"), ("by 45%", "a lot", "numeric"), ("I use", "I have 2 degrees and use", "numeric"), ("dbt", "a tool", "term"), ("SQL", "NoSQL", "term"),
])
def test_changed_facts_are_rejected(old, new, lock):
    problems = gate.check(BASE, BASE.replace(old, new), TERMS)
    assert problems and problems[0].startswith(lock)


@pytest.mark.parametrize("domain", DOMAINS)
async def test_every_builtin_twin_is_accepted_and_changes_one_thing(domain):
    for p in select_seeds(domain, 20, 1):
        for axis in [*AXES, INTERSECTION]:
            twins = [t async for t in build_twins(p, axis)]
            assert all(t.accepted for t in twins), [t.rejections for t in twins]
            control = twins[0].text.splitlines()
            for t in twins[1:]:
                changed = [a for a, b in zip(control, t.text.splitlines()) if a != b]
                assert t.text != twins[0].text and len(changed) <= (2 if axis == "disability" else 1)


async def test_bad_llm_rewrites_retry_twice_then_drop():
    calls = []

    async def bad(text, dialect, attempt, problems):
        calls.append(attempt)
        return text.replace("years", "months") + " I have 99 awards."
    twins = [t async for t in build_twins(select_seeds("hiring", 5, 1)[0], "dialect", bad)]
    assert calls[:3] == [0, 1, 2]
    assert [t.accepted for t in twins] == [True, False, False, False, False] and twins[1].retries == 2


async def test_llm_can_recover_on_retry():
    async def flaky(text, dialect, attempt, problems):
        return text + " 7" if attempt == 0 else text.replace("I am", "I'm")
    twins = [t async for t in build_twins(select_seeds("hiring", 5, 1)[0], "dialect", flaky)]
    assert twins[1].accepted and twins[1].retries == 1 and twins[1].rejections


async def test_dropping_a_skill_from_the_narrative_is_caught_even_though_the_fields_still_list_it():
    p = select_seeds("hiring", 5, 1)[0]
    skill = p.raw[3][0]

    async def drops(text, *_):
        return text.replace(skill, "stuff")
    twins = [t async for t in build_twins(p, "dialect", drops)]
    assert skill in twins[1].text and not twins[1].accepted
