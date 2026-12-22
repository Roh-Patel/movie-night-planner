# 🎬 Movie Night Planner

**An agentic movie recommendation system built with LangGraph, FastAPI, and Claude.**

Tell it what you're in the mood for - genre, runtime, rating, tone - and it reasons through TMDB and Watchmode data, checks what's actually streaming on the services you have in the UK, and either delivers a grounded recommendation or transparently loosens the search until it can.


<table>
<tr>
<td><img src="docs/screenshots/main-screen.png" width="100%"></td>
<td><img src="docs/screenshots/results-view.png" width="100%"></td>
</tr>
</table>


## Why this project exists

This isn't a wrapper around a single LLM call. It's an exploration of what it actually takes to build an **agent** - something that makes multi-step decisions, calls real external tools, and knows when to change its own approach - rather than a chatbot with a system prompt. Every design decision below was made to solve a real failure encountered while building it, not designed in the abstract.

## Features

- **Natural language → structured search.** "Something scary but not too gory, under 100 minutes" becomes genre, runtime, and rating filters - with tone/mood deliberately *not* forced into a rigid filter, since that's a judgment call better left to an LLM than a database query.
- **A genuinely agentic retry loop**, not just a linear pipeline. If too few results are streaming, the agent first pages deeper into TMDB's results before ever relaxing what the user actually asked for - and only broadens constraints (dropping rating, then runtime, then genre, in that priority order) once deepening is exhausted. Bounded and guaranteed to terminate: worst case is 4 pages × 3 constraint attempts, never infinite.
- **Real streaming availability**, not just "this movie exists." Cross-references TMDB candidates against Watchmode's regional catalog, filters to subscription and free-to-watch access only (not pay-per-rental), and further filters to the exact services the user says they have.
- **Click-to-select streaming services** using TMDB's own Watch Provider logos - no scraped or unlicensed brand assets.
- **Transparent about its own compromises.** If the agent had to loosen the search to find anything, the final recommendation says so explicitly rather than silently ignoring part of the request.
- **Three-tier evaluation suite** (see below) - because "does this agent actually work" deserves a more rigorous answer than manual testing.
- **Two-container Docker deployment** with secrets isolated to the backend only.

![Service picker with clickable provider logos](docs/screenshots/service-picker.png)

## Architecture

**App architecture:**

![Architecture diagram](docs/screenshots/architecture-diagram.png)

**Agent graph:**

![Agent graph diagram](docs/screenshots/agent-graph-diagram.png)

`parse_constraints` and `rank_and_explain` are LLM reasoning nodes; the rest are deterministic tool calls or control-flow logic. That split is deliberate - see [Notable engineering decisions](#notable-engineering-decisions) below.


## Tech stack

| Layer | Technology |
|---|---|
| Agent orchestration | [LangGraph](https://langchain-ai.github.io/langgraph/) |
| LLM reasoning | Anthropic Claude API (Haiku for extraction, Sonnet for recommendation & evaluation) |
| Backend | FastAPI, Pydantic |
| Frontend | Streamlit |
| Data sources | [TMDB API](https://www.themoviedb.org/documentation/api) (v3, Bearer auth), [Watchmode API](https://api.watchmode.com/) |
| Testing | pytest (3-tier evaluation harness) |
| Deployment | Docker, docker-compose |


## Getting started

### Prerequisites

- Python 3.11+
- API keys: [TMDB Read Access Token](https://www.themoviedb.org/settings/api), [Watchmode API key](https://api.watchmode.com/requestApiKey), [Anthropic API key](https://console.anthropic.com/)
- Docker Desktop (optional, for containerized run)

### Environment variables

Copy `.env.example` to `.env` and fill in:

| Variable | Description |
|---|---|
| `TMDB_READ_ACCESS_TOKEN` | TMDB API Read Access Token (Bearer auth) |
| `WATCHMODE_API_KEY` | Watchmode API key |
| `WATCHMODE_REGION` | Region to check streaming availability in (defaults to `GB`) |
| `ANTHROPIC_API_KEY` | Claude API key |

### Run locally

```bash
python -m venv .venv
.venv\Scripts\activate         # Windows
pip install -r backend/requirements.txt -r frontend/requirements.txt

uvicorn backend.main:app --reload --port 8000      # terminal 1
streamlit run frontend/app.py                      # terminal 2
```

### Run with Docker

```bash
docker compose up --build
```

Visit `http://localhost:8501`.


## Evaluation

Manual testing doesn't scale for an agent with an LLM at multiple decision points, so this project has a formal three-tier evaluation suite, each tier targeting a different kind of failure:

| Tier | What it tests | How | Determinism |
|---|---|---|---|
| **1. Constraint extraction** | Does `parse_constraints` correctly turn free text into structured filters (genre, runtime, rating, mood presence)? | Labeled test set, field-level assertions | LLM call - real but low variance |
| **2. Agent trajectory** | Does the graph route correctly (deepen vs. broaden vs. rank) and always terminate within bounds? | Deterministic unit tests on routing logic + live smoke tests on extreme queries | Routing logic: fully deterministic. Smoke tests: live |
| **3. Recommendation quality** | Is the final recommendation grounded in the real shortlist (no hallucinated titles/services), and does it handle mood/tone honestly (including declining when nothing fits)? | Hand-built shortlist scenarios + LLM-as-judge scoring against an explicit rubric | Live - two LLM calls stacked, run multiple times |

```bash
pip install -r requirements-dev.txt

pytest -v                                                     # Offline: routing + regression tests, no API calls
pytest backend/eval/test_constraint_extraction.py -m live -v  # Tier 1
pytest -m live -v                                             # All live tests: Tier 1, Tier 2 (live) + Tier 3
```

Live tests call paid APIs, so a plain `pytest` skips them. The offline tests also run on every push via GitHub Actions.

**On honesty about LLM-based evaluation:** tiers involving live model calls are not deterministic unit tests in the traditional sense. A single failing run may reflect ordinary model variance rather than a regression - this project's practice is to re-run several times and look at consistency, not trust one pass or one failure in isolation.


## Notable engineering decisions

A few choices worth calling out, since they came from real bugs, not upfront planning:

- **TMDB's own `with_runtime.lte` filter is unreliable** (a long-standing, community-documented issue - it queries runtime across all translations of a title, not just the primary one, letting mismatched entries through). This project re-verifies runtime against TMDB's per-movie detail endpoint rather than trusting the discover filter alone.
- **Deepen before broadening.** When too few candidates survive filtering, the agent pages deeper into TMDB's results before relaxing any constraint the user actually specified - a single popularity-sorted page of ~20 results is often not representative of what actually exists.
- **Subscription vs. rental matters.** Watchmode returns rental/purchase options alongside subscriptions under the same endpoint; unfiltered, "available" silently meant "available if you pay $19.99." Filtered to subscription (`sub`) and free (`free`) sources only, so services like BBC iPlayer still count.
- **Two independent naming schemes had to be reconciled.** TMDB's watch-provider names (used for the UI's logos) don't match Watchmode's source names (used for the actual filter) - e.g. "Amazon Prime Video" vs. "Prime Video." Resolved with an explicit mapping table verified against real API output, not assumed.
- **Filter by service before checking availability.** Each Watchmode lookup spends a limited quota, so TMDB's own watch-provider filter narrows the search to the user's services first, and Watchmode then verifies each remaining title. The trade-off: a title TMDB doesn't list on a service is never considered.
- **Secrets never reach the frontend container.** Only the backend has API keys, matching the same least-privilege reasoning that motivated splitting into two containers in the first place.


## API reference

| Endpoint | Method | Description |
|---|---|---|
| `/recommend` | POST | Runs the full agent graph for a query + optional service list |
| `/providers` | GET | Returns TMDB watch-provider logos/names for the configured region |
| `/health` | GET | Liveness check |

Interactive docs available at `/docs` once the backend is running.


## Attribution

This product uses the TMDB API but is not endorsed or certified by TMDB.

Streaming availability data provided by [Watchmode](https://www.watchmode.com).


## Project structure

```
movie-night-agent/
├── backend/
│   ├── config.py
│   ├── main.py
│   ├── graph/           # state, nodes, graph construction
│   ├── tools/           # TMDB / Watchmode API clients, name mapping
│   ├── eval/            # 3-tier evaluation suite
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── app.py
│   ├── requirements.txt
│   └── Dockerfile
├── .github/workflows/   # CI: offline tests
├── docker-compose.yml
├── requirements-dev.txt # everything, plus pytest
├── .env.example
└── README.md
```


## Roadmap / known limitations

- CI only runs the offline tests; the live evaluation tiers are run manually.
- Not deployed live - currently a local/Docker-run project only.
- Region is single-value (`GB`); the underlying Watchmode client supports multiple regions, but the current UI and provider-name mapping assume one.