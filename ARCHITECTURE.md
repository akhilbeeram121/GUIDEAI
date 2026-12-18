# Architecture

## Overview

```text
Browser (React SPA)
   │  same-origin /api/*  (session cookie + X-CSRFToken)
   ▼
Django + DRF API ──────────────► PostgreSQL / SQLite
   │  enqueue job row (same transaction)          ▲
   ▼                                              │
Worker (run_worker) ── orchestrator ── six agents ┤ results persisted by the orchestrator
   │                     │                        │
   │                     ├─ LLM adapter (OpenAI-compatible, optional, budgeted)
   │                     ├─ Search adapter (Brave | labelled fixtures | none)
   │                     └─ Fetcher (allowlisted official domains)
Scheduler (run_scheduler) ── reminders → in-app notifications
```

Four processes share one database: the API, the worker, the scheduler and (in development) the Vite
dev server. In production Django also serves the built SPA through WhiteNoise, so the browser talks
to a single origin.

## Backend apps (`backend/apps/`)

| App | Responsibility |
|---|---|
| `accounts` | Custom user (email login), registration, login/logout, password change, account export and deletion |
| `businesses` | Workspaces (one per business), the canonical profile schema, facts with provenance, immutable profile versions, the briefing question catalogue |
| `conversations` | Onboarding briefing turns and follow-up chat ("Ask GuidAI") with intent routing |
| `agents` | Six specialist agents, orchestrator, provider adapters, prompts, output schemas, evaluation suite, analysis runs and executions, usage accounting |
| `evidence` | Research evidence, market findings, competitors (sourced or owner-added) |
| `finance` | Assumptions, deterministic calculations, cash book, sales and expense records, progress records |
| `requirements` | Reviewed requirements library, passages, BM25 retrieval, applicability rules, per-business requirement records |
| `tasks` | Roadmap versions (proposed/approved/rejected), tasks, dependencies, revisions |
| `reports` | Immutable report snapshots, comparison, PDF export (ReportLab) |
| `notifications` | Preferences, reminders, in-app notifications, scheduler |
| `integrations` | CSV import, read-only sandbox accounting connector, import preview/commit, duplicate and change detection, encrypted credentials |
| `analytics` | Product analytics events, trends, forecast evaluations |
| `jobs` | Database-backed job queue and worker |
| `common` | Response envelope, session authentication returning 401, request IDs, workspace scoping, money helpers |

## Request handling

* **Authentication.** Django sessions with CSRF protection (PRD §30). The SPA fetches
  `/api/auth/csrf/` and sends `X-CSRFToken` on unsafe methods. Unauthenticated API calls return 401
  (`SessionAuthentication401`); the SPA then redirects to sign-in and keeps the intended page.
* **Envelope.** Every JSON response is `{request_id, status, data, warnings, errors}`. `X-Request-ID`
  is accepted, generated when missing and logged with each request.
* **Isolation.** Every business-owned row references a workspace. Views resolve objects through the
  signed-in owner's workspaces (`WorkspaceScopedMixin`, `owned()`); anything else returns **404**,
  so other owners cannot even confirm that an ID exists. Agents receive context objects, never
  database access, so a prompt cannot reach another business's data.
* **Throttling.** Per-user scopes: `auth`, `analysis`, `chat`, `import`, `export` (configurable).
* **Idempotency.** `POST /api/businesses/{id}/analysis-runs/` accepts `Idempotency-Key`; the same key
  returns the same run, and the same key with a different payload returns 409.

## Analysis pipeline

1. The owner confirms the profile; this creates an immutable `ProfileVersion`. Analyses always run
   against a confirmed version, and later edits mark older reports as stale instead of changing them.
2. `POST /analysis-runs/` stores an `AnalysisRun` with one `AgentExecution` per selected module and
   enqueues a job row in the same transaction. The response is 202.
3. The worker claims the job with a conditional `UPDATE` (safe on SQLite and PostgreSQL), then the
   orchestrator runs **Business Understanding** first, the independent modules (market, competitors,
   finance, requirements) **in parallel threads**, and **Strategy & Roadmap** last.
4. Each module gets a call budget, timeout and one transient retry. A failure affects only that
   module; finance and requirements are deterministic and survive provider outages.
5. The orchestrator validates each output against its schema, persists evidence, findings,
   requirements and tasks, and builds a new immutable `BusinessReport` version.
6. Retrying a module re-runs it and its dependants only, keeps successful work and saves another
   report version. Market and competitor results are reused for 24 hours for the same profile version.

The SPA polls `GET /analysis-runs/{id}/` every two seconds while a run is queued or running.

## Follow-up chat

`apps/conversations/followup.py` classifies intent with deterministic rules (`apps/agents/intents.py`)
and calls only what the question needs: a finance question runs Business Understanding and Financial
Feasibility on the stated numbers; "what should I do this week?" is answered from saved tasks without
any agent call; requirement questions use the saved checklist and the reviewed library. Routing
(planned, executed and skipped modules) is stored on every assistant message.

## Background work

| Component | Mechanism |
|---|---|
| Job queue | `jobs_backgroundjob` rows, claimed atomically, stale locks recovered after 15 minutes, failures recorded with the error |
| Worker | `python manage.py run_worker` (poll interval `GUIDAI_WORKER_POLL_SECONDS`) |
| Scheduler | `python manage.py run_scheduler`; computes due reminders in each reminder's time zone, creates one notification per occurrence, then schedules the next |
| Tests | `GUIDAI_JOBS_EAGER=true` runs jobs synchronously |

Celery and Redis were not used: the PRD allows a database queue at this scale and it keeps
Windows setup to Python and Node only (see [DECISIONS.md](DECISIONS.md)).

## Frontend (`frontend/src/`)

| Path | Purpose |
|---|---|
| `App.tsx` | Routes; protected shell; lazy-loaded pages |
| `lib/api.ts` | Fetch client: CSRF, envelope unwrapping, typed `ApiError` with field errors |
| `hooks/` | Auth provider and TanStack Query hooks |
| `pages/business/*` | Overview, briefing, profile, analysis and runs, market, competitors, financials, requirements, roadmap, tasks, performance, reports, chat, integrations, settings |
| `components/ui/*` | shadcn-style primitives on Radix UI |
| `components/sections/*` | Report sections shared by pages, reports and PDF previews |
| `styles/tokens.css` | Brand and semantic colour tokens (owner-editable) |

Loading uses skeletons with a live region; every list has an empty state; errors show the server
message with a retry button. Status is always shown with text and an icon, never colour alone.

## Data lifecycle

* Profile versions, report snapshots and roadmap versions are append-only.
* Account deletion removes the user, every workspace and all dependent rows, and invalidates sessions.
* Integration credentials are encrypted with Fernet (`GUIDAI_ENCRYPTION_KEY`) and deleted on disconnect.
* Timestamps are stored in UTC and displayed in each business's time zone; money uses `Decimal`
  and is rounded only for display.
