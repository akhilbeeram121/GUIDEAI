# Development progress

## Phase status

| Phase | Scope | Status |
|---|---|---|
| 1 — first report | FR-001 – FR-013 | Done; PRD §27.3 checks pass (live providers blocked) |
| 2 — daily operations | FR-014 – FR-019 | Done; PRD §27.4 checks pass |
| 3 — reminders, imports, forecasts | FR-020 – FR-022 | Done; PRD §27.5 checks pass (live accounting provider blocked) |

The owner asked for all three phases without approval stops; each phase's §27 checks were still run
(see TEST_RESULTS.md).

## Log

| Step | Result |
|---|---|
| Read PRD v2.0 (§1–30, appendices) and inspected tooling | Node 20.16, Python 3.14 (3.13 installed via uv), gh, no Docker or PostgreSQL |
| Architecture and tooling | Django 5.2 + DRF, React 19 + Vite; decisions in DECISIONS.md |
| Authentication, workspaces, job queue | Session auth with CSRF, 404 isolation, database queue and worker |
| Briefing and profile | Rule-based extractor, six groups, follow-ups, conflicts, corrections, versions |
| Six agents and orchestrator | Parallel modules, budgets, retries, validation, evidence, reuse |
| Finance, requirements, reports | Decimal calculations, reviewed library with BM25, rules, report snapshots, PDF |
| Roadmap and tasks | Deterministic planner, revisions with approval, dependency checks |
| Phase 3 | Reminders and scheduler, CSV and sandbox connector, forecasting with backtest |
| Backend tests | 139 tests, ruff clean, OpenAPI generated |
| Frontend | All pages, accessible components, design tokens; 75 unit tests |
| Browser tests | 22 Playwright tests covering the twenty required flows, the five profiles and accessibility; eleven defects found and fixed |
| Tooling | setup/start/test PowerShell scripts (run with PowerShell 7), Dockerfile, Compose, CI |
| Documentation | README and the 16 supporting documents, generated schema and endpoint tables |

## Commits

The history on `main` is in logical checkpoints (`git log --oneline`): architecture; authentication
and worker; onboarding; agents and orchestrator; financial, requirements and reporting workflows;
roadmap and tasks; notifications, integrations and forecasting; backend tests; frontend; fixes from
end-to-end testing; frontend unit and browser tests; accessibility fixes; configuration fix; build
tooling; documentation.

## Open items for the owner

1. Add API keys (Brave Search and an OpenAI-compatible LLM) and run `run_ai_evals --mode configured`
   plus a live analysis of the bakery profile; record the live results separately.
2. Choose an accounting provider with a sandbox for a live read-only connector.
3. Push the repository to GitHub (command in the final report) so CI verifies PostgreSQL and Docker Compose.
4. Run `setup.ps1`, `start.ps1` and `test.ps1` on a Windows machine.
5. Review the requirements library entries before relying on them (reviewed 2026-12-18; re-review every 90 days).
