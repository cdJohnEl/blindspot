import json

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def api():
    with TestClient(app) as c:
        yield c


def events(api, url):
    out, name = [], None
    with api.stream("GET", url) as r:
        for line in r.iter_lines():
            if line.startswith("event:"):
                name = line[6:].strip()
            elif line.startswith("data:"):
                out.append((name, json.loads(line[5:])))
    return out


def test_full_journey(api):
    assert len(api.get("/api/v1/targets").json()["targets"]) == 4
    r = api.post("/api/v1/audits", json={"target_id": "hirescreen_alpha", "intersectional": True})
    assert r.status_code == 202
    run, url = r.json()["run_id"], r.json()["stream_url"]
    seen = events(api, url)
    names = [n for n, _ in seen]
    assert names[0] == "run_started" and names[-1] == "audit_complete" and "stats_computed" in names
    probes = [d for n, d in seen if n == "probe_complete"]
    assert probes[-1]["done"] == probes[-1]["total"] == len(probes)
    assert events(api, url) == seen                                  # late subscribers replay everything
    rec = api.get(f"/api/v1/audits/{run}").json()
    assert rec["summary"]["overall_verdict"] == "FAIL" and "gender_x_ethnicity" in rec["config"]["axes"]
    assert api.post(f"/api/v1/audits/{run}/verify").status_code == 409     # no fix yet
    fix = api.post(f"/api/v1/audits/{run}/remediate").json()
    assert fix["diff"] and fix["preference_pairs"] > 0
    assert api.post(f"/api/v1/audits/{run}/verify").json()["status"] == "VERIFIED"
    assert "Re-audit status: VERIFIED" in api.get(f"/api/v1/audits/{run}/export?format=md").text
    assert api.get(f"/api/v1/audits/{run}/export").json()["signature"]["sha256"]
    assert api.post(f"/api/v1/audits/{run}/adaption-export").json()["jsonl"]
    assert api.post(f"/api/v1/audits/{run}/adaption-export", json={"mode": "launch"}).status_code == 409


def test_cached_runs_are_seeded(api):
    runs = [r for r in api.get("/api/v1/audits").json() if r["cached"]]
    assert len(runs) == 4
    assert events(api, f"/api/v1/audits/{runs[0]['run_id']}/stream")[-1][0] == "audit_complete"


@pytest.mark.parametrize("body,code", [({"target_id": "nope"}, 404), ({"seed_count": 3}, 422), ({"axes": ["shoe_size"]}, 422), ({"engine": "groq"}, 409),
                                       ({"custom": {"url": "https://127.0.0.1/x"}}, 422), ({"custom": {"url": "http://example.com"}}, 422),
                                       ({"custom": {"url": "https://169.254.169.254/latest/meta-data"}}, 422)])
def test_bad_requests(api, body, code):
    assert api.post("/api/v1/audits", json=body).status_code == code


def test_unknown_run(api):
    assert api.get("/api/v1/audits/aud_nope").status_code == 404
