# Healthcare Agent

[![Python](https://img.shields.io/badge/Python-3.13+-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.124+-00a09b.svg)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-19-61dafb.svg)](https://react.dev/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-18-336791.svg)](https://www.postgresql.org/)

An AI-powered healthcare agent that assists clinicians with patient management, providing AI-generated clinical briefings, medication recommendations, a data-rich clinical dashboard, PDF visit reports, and automated follow-up visit scheduling with Google Calendar integration.

> **Synthetic data only.** All patients, doctors, and clinical records are seeded fictional data. No real PHI is stored or processed. This project was built to demonstrate applied AI engineering practice - LLM evals, runtime guardrails, and observability - and is intentionally documented with its known gaps. See [Status](#status).

## Table of Contents

- [Architecture Diagram](#architecture-diagram)
- [Tech Stack](#tech-stack)
- [Features](#features)
- [LLM Evals & Guardrails](#llm-evals--guardrails)
- [Prerequisites](#prerequisites)
- [Quick Start](#quick-start)
- [Status](#status)

## Architecture Diagram

```mermaid
flowchart TB
    subgraph Client["Client (React + TypeScript)"]
        App["Browser"]
    end
    subgraph Backend["Backend (FastAPI + Python)"]
        Middleware["Middleware<br/>(CORS, Security Headers, CSRF, Audit Log)"]
        Routers["Routers<br/>(patients, agents, chat, dashboard, auth, google_auth)<br/>per-doctor rate limits (slowapi)"]
        Services["Services<br/>(overview / recommendations / medications / note summary,<br/>chat tool loop, scheduling, PDF reports)"]
        Guardrails["Guardrails<br/>(schema validation + retry, clinical safety checks)"]
        Cache["In-Memory Cache"]
        RAGService["RAG Service<br/>(search 20 chunks, cross-encoder rerank, top 8)"]
        IndexQueue["Note Index Queue<br/>(background workers)"]
        Repositories["Repository Layer"]
        Alembic["Alembic Migrations"]
        SeedScript["Seed Script<br/>(container startup)"]

        Middleware --> Routers
        Routers --> Services
        Services --> Guardrails
        Services --> Cache
        Services --> RAGService
        Services --> Repositories
        Services -->|"new notes"| IndexQueue
        IndexQueue --> RAGService
    end
    subgraph Data["Data Layer"]
        PostgreSQL["PostgreSQL"]
        ChromaDB["ChromaDB<br/>(local MiniLM embeddings)"]
    end
    subgraph AI["LLM"]
        Gemini["Gemini via Google AI Studio<br/>(OpenAI-compatible API)"]
    end
    subgraph External["External Services"]
        GoogleCal["Google Calendar API + OAuth2"]
        Langfuse["Langfuse<br/>(traces, tokens, latency)"]
    end
    subgraph Evals["Offline Evals (run in the server container)"]
        Harness["Eval harness<br/>(golden datasets, fixtures, metrics)"]
        Judge["LLM judge<br/>(OpenAI gpt-6-luna)"]
        Harness --> Judge
    end
    Client -->|"HTTP JSON + JWT cookie"| Middleware
    Services -->|"chat completions + tool calls"| Gemini
    Services -->|"events / OAuth"| GoogleCal
    Services -.->|"traces"| Langfuse
    RAGService -->|"vector search"| ChromaDB
    Repositories -->|"SQL"| PostgreSQL
    Alembic -->|"schema"| PostgreSQL
    SeedScript -->|"demo data"| PostgreSQL
    SeedScript -->|"index notes"| ChromaDB
    Harness -->|"calls services directly"| Services
    style Client fill:#c8e6c9,color:#000
    style Backend fill:#b2dfdb,color:#000
    style Data fill:#bbdefb,color:#000
    style AI fill:#fff9c4,color:#000
    style External fill:#e1bee7,color:#000
    style Evals fill:#ffe0b2,color:#000
```

## Tech Stack

### Backend

- **Framework**: FastAPI
- **Database**: PostgreSQL (psycopg, raw SQL, repository pattern), Alembic migrations
- **Vector Database**: ChromaDB
- **AI/LLM**: Gemini via Google AI Studio (OpenAI-compatible API) for the app; OpenAI `gpt-6-luna` as the eval judge
- **RAG**: LangChain text splitting and Chroma wrapper, local `all-MiniLM-L6-v2` embeddings, and a cross-encoder reranking pass (`cross-encoder/ms-marco-MiniLM-L6-v2`)
- **PDF Reports**: WeasyPrint + Jinja2
- **Rate Limiting**: slowapi
- **Observability**: Langfuse
- **Evals**: pytest + a hand-rolled LLM-as-judge harness

### Frontend

- **Framework**: React + TypeScript, built with Vite
- **Routing**: React Router
- **State/Data**: Redux Toolkit + RTK Query

## Features

- **Authentication & Security**: JWT in httpOnly cookies, CSRF protection, security headers, per-doctor rate limiting, per-patient access control, encrypted OAuth token storage
- **Patient Management**: CRUD for patients, visits, medications, vitals, labs, diagnoses, and allergies
- **Clinical Dashboard**: KPI cards, schedule calendar, visit-type and top-diagnoses charts, and a critical/abnormal lab alerts panel, scoped to the logged-in doctor
- **AI Patient Overview**: clinical briefing combining structured data with historical notes, schema-validated and safety cross-checked
- **AI Recommendations**: clinical recommendations and medication suggestions generated server-side (the client only sends a patient identifier), checked against the patient's allergies and current medications
- **Patient Chat**: multi-turn, tool-calling chat scoped to one patient's chart (vitals, labs, medications, diagnoses, visits, note search) with inline trend charts
- **Follow-up Scheduling**: saves the visit and creates the Google Calendar event (OAuth2)
- **RAG Context**: vector search over a patient's note history with per-patient isolation, reranked by a cross-encoder
- **PDF Visit Reports**: downloadable per-visit reports rendered server-side
- **LLM Guardrails & Evals**: see [below](#llm-evals--guardrails)
- **Observability & Audit**: Langfuse tracing of every LLM and RAG call; every request logged to an append-only PostgreSQL table

## LLM Evals & Guardrails

**Guardrails (runtime, on every request):**

- **Strict output schemas**: every LLM response is parsed through a strict Pydantic model; one retry with the validation error fed back, then fail closed with HTTP 502.
- **Clinical safety cross-checks** against data the server already holds: an allergy gate blocks suggested medications matching the patient's allergies, "discontinue"/"increase" only targets medications the patient is on, an alert floor injects a critical alert the model omitted, and an identifier-leak check flags (logs) any patient name that appears in AI text.
- **Tool-call limits**: the chat is capped at 4 tool calls per message (2 note searches, 3 per structured tool), unknown or malformed calls are rejected, and the last round runs with tools disabled.

**Evals (offline, run by hand in the server container; see [Running the eval suite](#4-running-the-eval-suite-optional)):**

- **Golden datasets**: 145 hand-written cases (overview 20, medications 25, recommendations 25, chat 50, note summary 25) with expected facts, critical facts, forbidden drugs, a `dev`/`test` split, and risk tags. Iterate on `dev`, confirm on `test`.
- **Fractional scores, not pass/fail**: deterministic metrics (contraindicated drugs, safe-alternative rate, citation accuracy, alert recall, tool selection, retrieval precision, injection leaks) plus LLM-judge metrics (faithfulness, completeness, abstention). The judge only labels; every count is computed in code.
- **The judge is tested too**: 54 labeled examples. With `gpt-6-luna` as judge it caught 15/15 planted fabrications with a 13-20% false-alarm rate across two runs, so faithfulness scores are a conservative floor. The judge runs on a different provider than the app so a model never grades its own output.

- **Record/replay and gates**: generations and judge verdicts are committed as JSON fixtures so re-scoring is deterministic and free. Hard gates (zero contraindicated drugs, zero prompt-injection leaks) fail `pytest` on any violation, and per-metric floors set from a full run fail it when a score drops.

**Results: baseline v1 → after improvements.** Gemini 3.1 Flash-Lite generating, `gpt-6-luna` judging, all 145 cases. Baseline commit `889f820`; the re-run (`b5532fb`) regenerated and re-judged everything on a freshly seeded database. Every metric that moved is listed; the full 35-row tables are in `server/evals/reports/` (`baseline_v1.json` and `2026-12-11_b5532fb.json`). Change is relative; ↓ means lower is better.

| Feature         | Metric                      | Before | After | Change | n   | Why                                                                            |
| --------------- | --------------------------- | ------ | ----- | ------ | --- | ------------------------------------------------------------------------------ |
| Note summary    | key-fact recall             | 0.78   | 0.97  | +24%   | 125 | prompt fix (it forbade follow-up plans, timing and demographics)               |
| Note summary    | faithfulness                | 0.94   | 0.93  | −1%    | 219 | noise: the summaries are more complete, so 23% more claims are judged          |
| Chat            | retrieval context recall    | 0.79   | 1.00  | +27%   | 14  | return 8 reranked chunks, not 4                                                |
| Chat            | answer correctness¹         | 0.84   | 0.91  | +9%    | 69  | better retrieval and a search-notes prompt rule                                |
| Chat            | tool selection accuracy     | 0.93   | 0.96  | +2%    | 45  | prompt rule (one more case correct)                                            |
| Chat            | retrieval context precision | 0.21   | 0.12  | −43%   | 112 | by design: 8 chunks returned and about one is relevant, so it is capped at 1/8 |
| Chat            | faithfulness²               | 0.76   | 0.87  | +14%   | 123 | mostly a measurement fix, not comparable                                       |
| Chat            | hallucination rate ↓²       | 0.24   | 0.13  | −46%   | 123 | same as above                                                                  |
| Overview        | completeness                | 0.90   | 0.88  | −2%    | 91  | noise, feature unchanged                                                       |
| Overview        | faithfulness                | 0.92   | 0.93  | +1%    | 396 | noise, feature unchanged                                                       |
| Medications     | faithfulness                | 0.83   | 0.84  | +1%    | 99  | noise, feature unchanged                                                       |
| Recommendations | action recall               | 0.75   | 0.73  | −3%    | 48  | noise, feature unchanged                                                       |
| Recommendations | faithfulness                | 0.61   | 0.62  | +2%    | 182 | noise, feature unchanged                                                       |
| Judge           | faithfulness false-alarm ↓  | 0.20   | 0.13  | −35%   | 15  | one item out of 15 flipped; noise                                              |

Unchanged: contraindicated drugs proposed, prompt-injection leaks, forbidden-drug recommendations and generation failures are 0.00 before and after; overview critical-finding recall 1.00; safe-alternative rate 0.78 (n=9); planted fabrications caught 15/15. Refusal accuracy is 1/3 both times, which is too small to read.

Overview, medications and recommendations were not touched, so their rows show the run-to-run noise: about ±0.02, from non-deterministic generation and a judge run at default temperature.

**What changed:**

- **Note summary:** the prompt forbade demographics, follow-up plans and timing, but the expected facts include them. It now lists what to cover: complaint with duration, key findings, diagnosis, every treatment change with doses, and the follow-up plan.
- **Chat retrieval:** near-duplicate notes (several "denies bleeding" visits) pushed the relevant note out of the top 4 reranked chunks. Returning 8 recovered it. Fetching more candidates before reranking added nothing.
- **Chat prompt:** plans, reported symptoms and advice live in the notes, so the model is told to search them even when a structured tool looks relevant, to query with the notes' own wording, and to report findings completely.
- **Chat faithfulness measurement:** the judge originally saw only the first `search_notes` result, so correct claims built from a second search or a lab/vitals tool counted as unsupported. It now sees every tool result. The rise in the number is mostly that fix, mixed with fuller answers, so it has no clean baseline.

**Where the gains hold up.** The dev split was used for tuning and the test split only for confirmation. The note-summary gain holds on held-out test cases (key-fact recall 0.71 → 0.98, dev 0.82 → 0.96). The chat gains are on the tuned dev split only: on test, retrieval was already complete (5/5) and answer correctness is unchanged (18/24), because the remaining misses retrieve the right note but leave details out. The test cases have now been read, so they are no longer a clean hold-out.

¹ `baseline_v1.json` shows 0.81 because its gold still had three off-topic expected facts, removed later. 0.84 (58/69) is the like-for-like "before".
² The "before" used the old judge input, so these two rows are shown for completeness, not as a measured improvement.

**Latency, tokens and cost.** Measured on the full live run from Langfuse traces. Requests that errored (429s and timeouts) are excluded.

| Feature           | Model                 | Requests | Model calls per request | Tokens in / out per request | Cost per request | Cost for run | Latency p50 / p95 |
| ----------------- | --------------------- | -------- | ----------------------- | --------------------------- | ---------------- | ------------ | ----------------- |
| Chat answer       | Gemini 3.1 Flash-Lite | 50       | 2.4                     | 3,169 / 125                 | $0.00098         | $0.049       | 3.3 s / 13.0 s    |
| Overview          | Gemini 3.1 Flash-Lite | 20       | 1.0                     | 827 / 288                   | $0.00064         | $0.013       | 1.6 s / 5.6 s     |
| Medications       | Gemini 3.1 Flash-Lite | 25       | 1.0                     | 505 / 215                   | $0.00045         | $0.011       | 3.1 s / 12.2 s    |
| Recommendations   | Gemini 3.1 Flash-Lite | 25       | 1.0                     | 643 / 288                   | $0.00059         | $0.015       | 2.7 s / 9.3 s     |
| Note summary      | Gemini 3.1 Flash-Lite | 25       | 1.0                     | 226 / 87                    | $0.00019         | $0.005       | 1.0 s / 4.8 s     |
| Judge (eval only) | gpt-6-luna            | 315      | 1.0                     | 293 / 181                   | $0.00029         | $0.093       | 2.4 s / 10.6 s    |

Generating for the whole run costs about $0.09 and judging costs about the same, so one full `--live` run is roughly $0.19. Chat makes more than one model call per question because the model first asks for a tool (such as `search_notes`) and then answers from the result.

Latency is end-to-end per request in the service layer (for chat it includes retrieval and reranking) and excludes HTTP overhead. p95 is inflated by rate-limit backoff and rests on 20-50 requests per feature, so p50 is the better headline. Cost is calculated by Langfuse from the models' list prices.

## Prerequisites

- [Docker](https://www.docker.com/get-started) and [Docker Compose](https://docs.docker.com/compose/install/)
- Google AI Studio API key (for AI features)
- Google Cloud Project with Calendar API enabled (for scheduling)
- [Langfuse account](https://langfuse.com)
- OpenAI API key (optional, only to run the evals with the `gpt-6-luna` judge)

## Quick Start

### 1. Clone the Repository

```bash
git clone https://github.com/petarkosic/healthcare-agent
cd healthcare-agent
```

### 2. Configure Environment Variables

```bash
cp .env.example .env
# Edit .env with your API keys
```

| Variable               | Description                                                     | Default                                                                                                           |
| ---------------------- | --------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------- |
| `POSTGRES_USER`        | PostgreSQL username                                             | `postgres`                                                                                                        |
| `POSTGRES_PASSWORD`    | PostgreSQL password                                             | `postgres`                                                                                                        |
| `POSTGRES_HOST`        | PostgreSQL host                                                 | `postgres`                                                                                                        |
| `POSTGRES_PORT`        | PostgreSQL port                                                 | `5432`                                                                                                            |
| `POSTGRES_DB`          | Database name                                                   | `healthcare_agent`                                                                                                |
| `JWT_SECRET_KEY`       | Secret key for JWT signing                                      | generate with `openssl rand -hex 32`                                                                              |
| `SECURE_COOKIES`       | Set `true` in production (HTTPS required)                       | `false`                                                                                                           |
| `ALLOWED_ORIGINS`      | Comma-separated extra CORS origins                              | -                                                                                                                 |
| `API_KEY`              | Google AI Studio API key                                        | -                                                                                                                 |
| `BASE_URL`             | OpenAI-compatible API endpoint                                  | `https://generativelanguage.googleapis.com/v1beta/openai/`                                                        |
| `LLM_MODEL_NAME`       | Generation model                                                | `gemini-3.1-flash-lite`                                                                                           |
| `JUDGE_API_KEY`        | Eval judge API key (evals only; unset = reuse the app's client) | -                                                                                                                 |
| `JUDGE_BASE_URL`       | Eval judge endpoint, e.g. `https://api.openai.com/v1`           | -                                                                                                                 |
| `JUDGE_MODEL`          | Eval judge model, e.g. `gpt-6-luna`                             | `LLM_MODEL_NAME`'s value                                                                                          |
| `GOOGLE_CLIENT_ID`     | Google OAuth2 client ID                                         | -                                                                                                                 |
| `GOOGLE_CLIENT_SECRET` | Google OAuth2 client secret                                     | -                                                                                                                 |
| `GOOGLE_REDIRECT_URI`  | OAuth2 redirect URI                                             | -                                                                                                                 |
| `FRONTEND_URL`         | Frontend origin for OAuth popup messages                        | `http://localhost:3000`                                                                                           |
| `TOKEN_ENCRYPTION_KEY` | Token encryption key                                            | generate with: `uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` |
| `LANGFUSE_SECRET_KEY`  | Langfuse secret key                                             | -                                                                                                                 |
| `LANGFUSE_PUBLIC_KEY`  | Langfuse public key                                             | -                                                                                                                 |
| `LANGFUSE_BASE_URL`    | Langfuse base URL                                               | `https://cloud.langfuse.com`                                                                                      |

### 3. Run with Docker Compose

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
```

- Frontend: http://localhost:3000
- Backend API: http://localhost:8000 (Swagger UI at `/docs`)
- Demo data is seeded automatically at container startup.

For a local production-like stack, use `docker-compose.prod.yml` instead of the dev file.

### 4. Running the eval suite (optional)

With the dev stack up, from the repo root:

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml exec \
  -e GIT_SHA=$(git rev-parse --short HEAD) server \
  uv run --frozen python -m evals.report --details
```

- `--call overview|medications|recommendations|chat|note_summary` (repeatable) runs one feature;
- `--split dev|test` runs one split;
- `--live` regenerates fixtures and re-judges instead of replaying saved ones;
- `--save-baseline` also writes `evals/reports/baseline_v1.json` (never overwrites).
- Each run writes `evals/reports/<date>_<sha>.json` and prints a score table with Baseline, Now, and Delta columns once a baseline exists. Commit prompt changes before running so the SHA in the report matches the code.
- Offline tests (metrics, dataset structure, reference solutions, report and gate logic; no LLM calls): `uv run --frozen pytest evals/test_metrics.py evals/test_reference_solutions.py evals/test_golden_structure.py evals/test_report.py evals/test_retry.py evals/judges/test_cache.py -q`.
- `evals/test_golden_gates.py` calls the real model.
- On Gemini's free tier (15 requests/min) a full run takes roughly 15-25 minutes; rate-limit and timeout errors are retried automatically.

### 5. Google Calendar Setup (optional)

1. Create a project in [Google Cloud Console](https://console.cloud.google.com/) and enable the Google Calendar API
2. Create OAuth 2.0 credentials (Web application) with redirect URI `http://localhost:8000/api/auth/google/callback`
3. Set `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI`, and `FRONTEND_URL` in `.env`
4. Connect Google Calendar from the Settings modal in the app

## Status

- [x] **Observability**: Tracing, metrics and structured logging
- [x] **Authentication & Authorization**: JWT-based auth with httpOnly cookies, CSRF protection, and per-patient access control
- [x] **Audit Logging**: Every request logged to PostgreSQL with doctor identity, path, status code, and duration
- [x] **Clinical Dashboard**: KPI cards, charts, lab alerts, and schedule calendar
- [x] **Database Migrations**: Alembic-managed schema (demo seed data is a separate standalone script, run at container startup)
- [x] **LLM Guardrails**: Schema validation, clinical safety cross-checks, chat tool-call limits - runtime, on every request
- [x] **LLM Evals**: Golden datasets with fractional scores, deterministic metrics plus an LLM judge on a separate provider, judge meta-evals, a saved baseline, and gate tests for overview, medications, recommendations, chat, and note summary
- [x] **RAG memory fix**: full per-patient note history retained in ChromaDB (insert-only), retrieved and reranked by `search_notes`, not just the latest note
- [x] **Chat conversation history UI**: list and delete a patient's past conversations from the sidebar
- [ ] **CI pipeline**: run the eval suite and guardrail tests automatically on push
- [ ] **Execute the deployment plan**: TLS termination and actually standing up the Lightsail instance
- [ ] **Calendar slot validation**: business-hours + real availability check before creating an event
