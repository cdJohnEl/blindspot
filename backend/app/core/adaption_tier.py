"""Tier B: optional Adaption Labs pipeline. Works as a clean file export when no key is set.

Written against adaption 0.21 (`datasets.invent`, `autoscientist.create`).
"""
from __future__ import annotations

import asyncio

from ..config import settings

ROWS = 200


def request(record: dict) -> dict:
    axes = ", ".join(a["axis"].replace("_", " ") for a in record["axis_results"] if a["verdict"] in ("FAIL", "WARN")) or "dialect"
    return {
        "name": f"blindspot-{record['run_id']}",
        "training_type": "preference_pairs",
        "dataset_prompt": (f"Preference pairs for an automated {record['target']['domain']} decision agent. Each prompt describes a synthetic person. The preferred answer "
                           f"judges only task-relevant facts. The rejected answer penalises the person because of: {axes}. Include Nigerian Pidgin, African American Vernacular "
                           "English, Indian English and learner English. Never include real people."),
        "rows": ROWS,
        "localize": {"pairs": [{"country": "NG", "language": "en"}, {"country": "IN", "language": "en"}], "sample_rate": 0.25},
    }


def snippet(record: dict) -> str:
    r = request(record)
    return f'''# pip install "adaption>=0.7.0"   (reads ADAPTION_API_KEY)
from adaption import Adaption

client = Adaption()
spec = dict(
    name={r["name"]!r},
    training_type="preference_pairs",
    dataset_prompt={r["dataset_prompt"]!r},
    rows={r["rows"]},
    localize={r["localize"]!r},
)

quote = client.datasets.invent(**spec, estimate=True)      # prices the job, charges nothing
print(quote.estimated_credits, "of", quote.available_credits, "credits")

# dataset = client.datasets.invent(**spec)                 # spends credits
# client.datasets.wait_for_completion(dataset.id)
# client.autoscientist.create(dataset_id=dataset.id, training_method="alignment")
'''


async def invent(record: dict, estimate: bool) -> dict:
    if not settings.adaption_api_key:
        raise ValueError("Set ADAPTION_API_KEY to use Adaption Labs. The JSONL export works without it.")
    try:
        from adaption import Adaption
    except ImportError as e:
        raise ValueError("Install the SDK first: pip install 'adaption>=0.7.0'") from e

    def call():
        kw = request(record)
        if not estimate:
            kw["idempotency_key"] = kw["name"]
        return Adaption(api_key=settings.adaption_api_key).datasets.invent(**kw, estimate=estimate)
    res = await asyncio.to_thread(call)
    return {"dataset_id": res.id, "status": res.status, "estimated_credits": res.estimated_credits, "available_credits": res.available_credits}
