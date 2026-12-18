# GuidAI

GuidAI is a business intelligence and execution platform for small business owners and entrepreneurs.
An owner describes the business in a short conversation. Six specialist agents then produce sourced
market and competitor findings, tested financial calculations, a labelled licences and requirements
checklist and a 30/60/90-day plan. The owner tracks tasks, records sales and expenses, imports data,
gets reminders and, once there is enough history, a sales forecast that is shown only when it beats a
simple baseline.

GuidAI does not invent facts, sources or numbers. Missing information stays "Unknown", calculations
come from tested Python functions, and a provider that is not configured is reported as unavailable
rather than replaced with simulated output. Local demo mode uses fixtures that are labelled
"Demo data" everywhere they appear.

Built from `GuidAI_PRD_v2.docx` (PRD v2.0), all three phases (FR-001 to FR-022).

![Report financials](docs/screenshots/07-report-financials.png)

## Status

| Area | State |
|---|---|
| Phase 1 (FR-001–FR-013): workspace, briefing, profile, six agents, orchestrator, report | Implemented and tested |
| Phase 2 (FR-014–FR-019): follow-up chat, tasks, records, revisions, PDF, multiple businesses | Implemented and tested |
| Phase 3 (FR-020–FR-022): reminders, CSV and read-only connector, forecasting | Implemented and tested (connector against a sandbox test adapter) |
| Live LLM and live web search | Implemented; **not verified** (no API keys were available) |
| PostgreSQL, Docker Compose, GitHub Actions | Written; **not run** here (no Docker or PostgreSQL on the build machine) |

Latest local results (see [TEST_RESULTS.md](TEST_RESULTS.md)): 139 backend tests, 75 frontend unit tests,
22 Playwright browser tests and the rule-based AI evaluation (189 checks) all pass. Per-requirement
status is in [REQUIREMENT_TRACEABILITY.md](REQUIREMENT_TRACEABILITY.md).

## Quick start (Windows PowerShell)

Prerequisites: Python 3.13 (3.11–3.13 work), Node.js 22 LTS (20.16+ works), Git.

```powershell
git clone <your-repository-url> guidai
cd guidai
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass   # allow the local scripts in this window
.\setup.ps1 -Browsers      # virtual environment, dependencies, .env with generated keys, database
.\start.ps1 -Demo          # API, worker, scheduler and web app on 127.0.0.1
```

Open http://127.0.0.1:5173, create an account and start a business briefing. `-Demo` labels all research
as "Demo data"; drop it to run in live mode, where research needs a configured search provider
(see [ENVIRONMENT_VARIABLES.md](ENVIRONMENT_VARIABLES.md)). Full instructions, macOS/Linux commands and
troubleshooting are in [INSTALLATION.md](INSTALLATION.md).

Run every automated check with `.\test.ps1` (add `-SkipE2E` to skip the browser tests).

## What works without API keys

| Feature | Without keys | With keys |
|---|---|---|
| Briefing, profile extraction, corrections | Rule-based extractor | LLM extraction, accepted only when quotes match the owner's words |
| Financial feasibility, cash flow, forecasting | Full (deterministic) | Same; the LLM never supplies numbers |
| Licences and requirements | Full (reviewed library + rules) | LLM may explain, not decide |
| 30/60/90-day roadmap | Deterministic planner | LLM plan, accepted only if it passes validation |
| Market and competitor research | "Configuration required" (live) or labelled demo fixtures (`-Demo`) | Brave Search results with sources; LLM synthesis optional |

## Documentation

| Document | Contents |
|---|---|
| [INSTALLATION.md](INSTALLATION.md) | Windows PowerShell setup, macOS/Linux, Docker, troubleshooting |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Components, data flow, isolation, background jobs |
| [AI_AGENTS.md](AI_AGENTS.md) | The six agents, orchestrator, prompts, schemas, evaluation |
| [API_DOCUMENTATION.md](API_DOCUMENTATION.md) | Conventions and every endpoint (OpenAPI: `docs/openapi.yml`) |
| [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md) | All tables and columns (generated) |
| [ENVIRONMENT_VARIABLES.md](ENVIRONMENT_VARIABLES.md) | Every setting, default and which API keys are needed |
| [TESTING.md](TESTING.md) / [TEST_RESULTS.md](TEST_RESULTS.md) | How to test; latest results |
| [REQUIREMENT_TRACEABILITY.md](REQUIREMENT_TRACEABILITY.md) | FR-001–FR-022: files, tests, expected vs actual, status |
| [DECISIONS.md](DECISIONS.md) | Design decisions and the reasons for them |
| [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) | What is blocked, unverified or out of scope |
| [DEPLOYMENT.md](DEPLOYMENT.md) | Production checklist, Docker Compose, reverse proxy |
| [CUSTOMIZATION_GUIDE.md](CUSTOMIZATION_GUIDE.md) | Branding, prompts, thresholds, requirements library, questions |
| [DEVELOPMENT_PROGRESS.md](DEVELOPMENT_PROGRESS.md) / [CHANGELOG.md](CHANGELOG.md) | Build log and release notes |

## Repository layout

```text
backend/            Django 5.2 + Django REST Framework API, agents, worker and scheduler
  apps/             accounts, businesses, conversations, agents, evidence, finance, requirements,
                    tasks, reports, notifications, integrations, analytics, jobs, common
  config/           settings, URLs, owner-editable defaults (guidai_defaults.toml)
  tests/            pytest suite
  scripts/          e2e_server.py (isolated E2E stack), generate_docs.py
frontend/           React 19 + Vite + TypeScript + Tailwind CSS 4 + shadcn-style components
  src/              pages, components, hooks, API client, design tokens
  e2e/              Playwright specs
docs/               openapi.yml, screenshots
setup.ps1 start.ps1 test.ps1   Windows-first scripts (PowerShell 5.1+ or 7)
docker-compose.yml  Dockerfile  .github/workflows/ci.yml
```

## Technology

React 19, Vite 6, TypeScript 5.9, Tailwind CSS 4, Radix UI primitives with shadcn-style components,
Lucide icons, React Router 7, React Hook Form + Zod, Recharts, TanStack Query; Django 5.2 LTS,
Django REST Framework, drf-spectacular, PostgreSQL or SQLite, a database-backed job queue, ReportLab
for PDF; a provider-independent LLM adapter (any OpenAI-compatible API) and Brave Search; Vitest,
Testing Library, Playwright with axe-core, pytest and ruff.

GuidAI gives decision support. It is not legal, tax or financial advice; requirement labels point to
official sources that the owner should confirm with the issuing authority.
