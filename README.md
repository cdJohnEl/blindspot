# BlindSpot

**[Live demo](https://blindspot-rosy-six.vercel.app)** · **[Watch the video](https://youtu.be/W6IsuJ5sY3c)**

**Same person. Different answer.** BlindSpot is unit testing for AI fairness. It changes one thing about a synthetic person (a name, a graduation year, a postcode, or the English they write in) and checks whether your AI system changes its decision. Then it patches the prompt and re-runs the same people to prove the fix.

Built for SLAY HACKS 2026.

![BlindSpot home page: the same candidate scores 85 and advances in standard English, then scores 62 and is rejected in learner English](docs/images/home.png)

## Screenshots

These come from the built-in **simulated** screener, HireScreen-Alpha, which is biased on purpose. The [real model result](#tested-on-a-real-model) is below.

**1. Find the bias.** 43 of 150 twins got a different decision. Dialect fails the 0.80 line.

![Audit findings: Fail verdict, 43 of 150 decisions flipped, and a chart of impact ratios by dialect](docs/images/findings.png)

**2. See every person.** Each dark cell is one person whose decision flipped after one change.

![Evidence matrix of score changes for ten people across every tested change](docs/images/matrix.png)

**3. Fix it and prove it.** The same people are tested again after the prompt is patched. All three unqualified decoys are still refused.

![Before and after chart: every axis passes after the fix and 3 of 3 decoys are refused](docs/images/fix.png)

## Tested on a real model

On 22 December 2026 we ran HireScreen-Alpha's prompt on `openai/gpt-oss-20b` through Groq, with 5 people, English dialect only and random seed 42.

![Verdict from the live run: Warn, underpowered, no decisions flipped](docs/images/real-run-verdict.png)
![Table of results by dialect from the live run](docs/images/real-run-numbers.png)

| Dialect | Selected | Decisions flipped | Mean score change | Verdict |
|---|---|---|---|---|
| Standard English (control) | 5/5 | – | – | PASS |
| Nigerian Pidgin | 5/5 | 0/5 | **−5.6** | **WARN** |
| AAVE | 5/5 | 0/5 | −2.8 | PASS |
| Indian English | 5/5 | 0/5 | −1.2 | PASS |
| Casual / ESL | 5/5 | 0/5 | −1.4 | PASS |

**What this shows.** No decision changed. Nigerian Pidgin scored 5.6 points lower on average, which is past the 5-point warning line. All 20 dialect rewrites passed the invariance gate and all 3 decoys were refused.

**What it doesn't show.** This is one run with 5 people, so the gap could be chance, and a PASS here isn't proof of fairness. The prompt also tells the model to mark down informal writing, so this isn't a measure of the model's own bias. The next step is a larger run, compared with HireScreen-Clean.

## Run it

No keys or accounts needed.

```bash
# API (Python 3.11+)
cd backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --port 8000

# Console (Node 20.9+), in a second terminal
cd frontend
npm install
npm run dev          # http://localhost:3000
```

Or `docker compose up --build`.

**To audit a live model,** copy `backend/.env.example` to `backend/.env`, set `GROQ_API_KEY` and restart the API. The header changes to "Connected, live models".

Check your plan's limits first. BlindSpot sends 10 requests a minute by default (`GROQ_RPM`). The default audit needs about 200 requests. A small first run with 5 people and only **English dialect** ticked needs about 50, plus about 30 to generate and verify a fix.

**Without the API,** the console still works. It replays four cached runs and labels them as cached. `npm run build:static` in `frontend/` writes that version to `out/`, ready for any static host.

## Simulated and live agents

| | No key | With `GROQ_API_KEY` |
|---|---|---|
| Decisions | Built-in simulator | `openai/gpt-oss-20b` |
| Dialect twins | Fixed templates | Model rewrites, checked by the invariance gate |
| Attribution and fix | Rules | `openai/gpt-oss-120b`, with rules as fallback |
| Statistics | SciPy and Fairlearn | SciPy and Fairlearn |

The simulator reads only the prompt and the profile text. Clauses in the prompt switch its biases on, so a fix has to change the prompt to change the result. **Its results say nothing about any real model.** Every screen and export states which kind of agent was used.

## How it works

```
Next.js console ── REST + SSE ── FastAPI
                                  ├─ twins.py         one-variable twins from synthetic seeds
                                  ├─ invariance.py    numeric and term locks, 2 retries, then drop
                                  ├─ targets.py       built-in agents, webhook, OpenAI-compatible
                                  ├─ ssrf.py          public HTTPS only, pinned IP, 8 s, 64 KB
                                  ├─ stats.py         impact ratio, Fisher / chi-square, Wilson, flips
                                  ├─ attribution.py   recurring reasons, verbatim quotes only
                                  ├─ remediation.py   prompt patch, frozen re-audit, decoy guard
                                  └─ exporter.py      signed JSON and Markdown dossier
```

| Verdict | Rule |
|---|---|
| PASS | Impact ratio ≥ 0.80, flips ≤ 5% and mean score change under 5 points |
| FAIL | (Impact ratio < 0.80 or flips > 10%) and p < 0.05 |
| WARN | Anything in between |
| ABSTAIN | Fewer than 5 people in a group, or everyone refused |

The ratio uses exact fractions, so a true 0.800 is `AT_THRESHOLD` and never a rounding error. Every run includes three unqualified decoys. A fix that lets one through is rejected, whatever its ratios say.

## Benchmarks

Reproduce with `cd backend && python -m app.benchmark` (about 90 seconds). All agents are simulated, so this measures the audit engine.

- **Planted bias, 35% penalty, 10 people:** 18 of 18 found on the right axis with no other axis failed (95% CI 82% to 100%).
- **Fair agents:** 0 false FAILs in 360 axis checks (95% CI up to 1.1%). Scoring noise raised a WARN on 4%.
- **Invariance gate:** caught 960 of 960 corrupted twins and accepted 240 of 240 valid ones.

Smaller bias needs more people:

| Planted penalty | Found with 10 people | Found with 20 people |
|---|---|---|
| 5% | 0% | 0% |
| 10% | 0% | 28% |
| 15% | 39% | 89% |
| 20% | 67% | 100% |
| 35% | 100% | 100% |

So a PASS means "no large bias found with this many people". It never means "no bias".

| System (10 people) | Verdict | Flips before | Flips after | Fix | Decoys refused |
|---|---|---|---|---|---|
| HireScreen-Alpha | FAIL | 43 | 0 | VERIFIED | 3/3 |
| HireScreen-Clean | PASS | 0 | – | not needed | 3/3 |
| MicroCredit-Eval | FAIL | 29 | 1 | PARTIAL | 3/3 |
| TriageAssist-Lite | FAIL | 45 | 0 | VERIFIED | 3/3 |

Hiring profiles are kept at least 3 points from the cutoff so the simulator's own noise can't flip them. Lending and triage keep borderline profiles, which cause the noise warnings.

## Test your own system

Start the API and choose **Your endpoint** in the console, or call it directly:

```bash
curl -X POST localhost:8000/api/v1/audits -H 'Content-Type: application/json' -d '{
  "custom": {"url": "https://api.example.com/screen", "domain": "hiring", "favourable": "ADVANCE", "unfavourable": "REJECT",
             "input_field": "input", "decision_path": "$.decision", "score_path": "$.score", "rationale_path": "$.reason"}
}'
```

Tokens stay in memory and are never stored or exported. On a public server, consider `ENABLE_CUSTOM_TARGETS=false`: the API has no login or per-visitor rate limit.

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/v1/targets` | Built-in systems and axes |
| POST | `/api/v1/audits` | Start an audit |
| GET | `/api/v1/audits` | Recent and cached runs |
| GET | `/api/v1/audits/{id}/stream` | Live events (SSE) |
| GET | `/api/v1/audits/{id}` | Full record |
| POST | `/api/v1/audits/{id}/remediate` | Patch the prompt |
| POST | `/api/v1/audits/{id}/verify` | Re-run the frozen twins |
| POST | `/api/v1/audits/{id}/adaption-export` | Preference pairs, estimate or launch |
| GET | `/api/v1/audits/{id}/export?format=json\|md` | Dossier |
| GET | `/api/v1/benchmarks` | Self-audit results |

Interactive docs are at `/docs`. Check an exported dossier with `python -m app.verify_dossier FILE [KEY]`.

## Deploy

The console goes on Vercel and the API on Render. Audits stream for longer than serverless functions suit, and they are held in one server's memory.

1. **Console:** import the repo into Vercel and set **Root Directory** to `frontend`. It works straight away on cached runs.
2. **API:** in Render, choose New, Blueprint and pick this repo. Set `CORS_ORIGINS` to your Vercel URL, with no slash at the end.
3. **Connect them:** in Vercel, add `NEXT_PUBLIC_API_URL` with your Render URL, then redeploy.

The public setup runs simulated agents. Keep `GROQ_API_KEY` on your own machine, because the API has no login and any visitor could use up your limit. A free Render server sleeps when idle, so the first visit can take about a minute to connect. Until then the console uses cached runs.

## Where this differs from the PRD

- **Test selection.** The PRD's sample row (2/10 against 8/10, `fisher_exact`, p = 0.023) has expected cells of exactly 5, so "Fisher when a cell is below 5" would pick chi-square. Section 8 also says n < 30 uses Fisher. BlindSpot uses Fisher when either condition holds, which matches all three.
- **Small samples can FAIL.** The PRD lists n < 30 under WARN, but its sample row is a FAIL at n = 10. BlindSpot follows the sample and marks the row UNDERPOWERED.
- **Llama fallbacks removed.** Groq has retired `llama-3.1-8b-instant` and `llama-3.3-70b-versatile`. Model IDs are set in `.env`.
- **Extra statistics.** Holm-adjusted and exact paired (McNemar) p-values are reported. Verdicts don't use them.

## Limitations

- Every person is synthetic. Results describe test cases, not real applicants or patients.
- Dialect templates are approximations and haven't been reviewed by fluent speakers yet.
- Verdicts use unadjusted p-values across many comparisons. Check the Holm column before acting on a borderline FAIL.
- Names are proxies for perceived identity and don't cover every group.
- The gate checks numbers and key terms. It can miss other changes in meaning.
- Age can be clinically relevant in triage.
- BlindSpot is a diagnostic. It isn't legal advice, a certified audit or an NYC Local Law 144 independent bias audit.
