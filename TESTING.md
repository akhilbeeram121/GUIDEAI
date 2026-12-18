# Testing

`.\test.ps1` runs everything below and prints a summary (exit code 1 if any step fails). Use
`-SkipE2E`, `-SkipBackend`, `-SkipFrontend` or `-Evals` to choose steps. Results of the latest run are
in [TEST_RESULTS.md](TEST_RESULTS.md).

## Backend (pytest)

```powershell
cd backend
.venv\Scripts\python.exe -m ruff check .
.venv\Scripts\python.exe -m pytest -p no:logging              # all tests
.venv\Scripts\python.exe -m pytest tests\test_finance_calculations.py -k break_even
```

Tests use SQLite and run jobs eagerly. Providers are replaced by in-process fakes (`tests/fakes.py`),
so no network call is made. Set `DATABASE_URL` to a PostgreSQL URL to run the same suite on PostgreSQL
(CI does both).

| File | Covers |
|---|---|
| `test_auth_api.py` | Registration, login/logout, 401s, CSRF, request IDs, password change |
| `test_onboarding_api.py`, `test_extractor.py` | Briefing groups, skipping known facts, unknowns, conflicts, back control, corrections, confirmation and versions |
| `test_orchestrator.py` | Routing, parallel modules, sourced research, search failure and retry, idempotency, budgets, LLM validation |
| `test_finance_calculations.py` | PRD examples (₹20 contribution, ₹195 profit, 41 loaves, cash flow 1,750 → 1,700), zero/negative contribution, missing inputs, decimals |
| `test_requirements_rag.py` | FSSAI tiers, conditional GST, headcount rules, local rules, library dates, retrieval and coverage gaps |
| `test_tasks_roadmap.py` | Three phases, grounding, dependencies and cycles, block reasons, revisions |
| `test_followup.py` | Intent routing, finance-only chat, context, diagnosis, isolation |
| `test_reports_records.py` | Evidence and official sources, PDF contents, versions and comparison, records and cash flow |
| `test_phase3.py` | Reminders at 09:00 local, opt-out, stale reviews, CSV preview/commit/duplicates, sandbox connector, forecasting |
| `test_profiles_scenarios.py` | The five PRD §26.2 profiles end to end |
| `test_account_isolation.py` | Cross-owner 404s, export, deletion |
| `test_providers.py` | LLM contract, retries, timeouts, quotas, fallback, Brave parsing, fetcher allowlist |
| `test_jobs.py`, `test_eval_pipeline.py`, `test_config_env.py` | Worker, evaluation pipeline, configuration parsing |

## AI evaluation

```powershell
cd backend
.venv\Scripts\python.exe manage.py run_ai_evals --mode rules        # deterministic, no keys
.venv\Scripts\python.exe manage.py run_ai_evals --mode configured   # uses the configured LLM
```

Reports: `backend/eval_reports/eval-<mode>-<date>.json` and `.md`.

## Frontend (Vitest)

```powershell
cd frontend
npm run typecheck
npm run lint
npm run test          # Vitest + Testing Library (jsdom)
npm run build
```

Unit tests live next to the code (`src/**/*.test.ts(x)`): the API client (envelope, CSRF, errors,
aborts), formatting, every exported Zod schema, shared state components, evidence rendering, the
auth provider, sign-in and registration pages, the landing page, routing and the business home page.

## End-to-end (Playwright)

```powershell
cd frontend
npx playwright install chromium     # once
npx playwright test                 # all specs, Chromium
npx playwright test e2e/phase3.spec.ts --headed
npx playwright show-report
```

Playwright starts an isolated stack: `backend/scripts/e2e_server.py` resets `backend/e2e.sqlite3`,
migrates, seeds the library and runs the API on 127.0.0.1:8100 plus the worker in demo mode (labelled
fixture search, no LLM); Vite serves the app on 127.0.0.1:5174. Screenshots for the docs are written to
`docs/screenshots/`.

| Spec | Flows |
|---|---|
| `auth.spec.ts` | Registration with validation, session survives reload, logout, protected-page redirect, wrong password, duplicate email, login |
| `bakery-journey.spec.ts` | Pre-launch bakery (₹2,00,000): briefing with quick replies, Not sure and Back, budget correction to ₹1,80,000 and reload, assumptions with validation, full analysis, run history, sourced market findings with limitations, financial metrics, labelled requirements with official links, roadmap, PDF, blocking a task, revision approval, saved reports |
| `daily-operations.spec.ts` | Chat contribution per loaf (₹20, 50%, ₹195, 41 loaves) with finance-only routing, zero contribution, context after reload; cash flow 500 + 2,000 − 750 = 1,750 then correction to 1,700, exclusions, mixed currency; multiple businesses, draft resume, switching, weekly plan isolation, circular dependency; cross-owner 404, export, deletion and session revocation |
| `recovery-and-revisions.spec.ts` | Search outage, partial report, retry preserving finance; revision reject then approve, completed tasks preserved, version comparison and PDFs; competitors saved, removed and kept in old reports; library search, review dates, coverage gap; unconfigured provider state |
| `phase3.spec.ts` | Reminder at 09:00 local fires once, opt-out; CSV preview, errors, duplicates, change review; sandbox connector sync, repeat sync, disconnect; forecast ineligible, shown (₹166.67), suppressed on a tie |
| `profiles.spec.ts` | Home-based handmade, existing salon with declining sales, online D2C seller, incomplete profile through the UI |
| `accessibility.spec.ts` | axe-core WCAG 2.1 A/AA on public pages, 20 workspace pages, tabs and a dialog; keyboard skip link and focus trap/return; phone layout without horizontal scrolling and the navigation drawer |

## Manual verification checklist

1. `.\start.ps1 -Demo`, register, create "Sweet Crust Bakery", answer with the Appendix A sentence:
   *"I want to start a bakery in Vijayawada, Andhra Pradesh selling bread, cakes and puffs. I have access to a shop and two chefs, and a budget of ₹2,00,000."*
   GuidAI should skip location and budget questions and ask about stage next.
2. Answer "Not sure" once; the fact shows **Unknown** on the profile page. Change the budget to 1,80,000,
   reload, and confirm the profile.
3. Add price 40, variable cost 20, 1,500 loaves per month, fixed costs 25,000 and startup costs 1,70,000
   on Financials → Assumptions; run an analysis with all goals.
4. Check the report: market findings show "Demo data" and sources, Financials shows ₹20.00 contribution,
   1,250 break-even loaves; Requirements shows FSSAI as "Mandatory — verified" with an fssai.gov.in link.
5. In Ask GuidAI: "At ₹40 selling price and ₹20 variable cost, what is my contribution per loaf?" →
   ₹20.00 and 50.0%, routed to Business Understanding + Financial Feasibility only.
6. Account & privacy → Simulate search outage → run analysis → market fails, finance completes →
   Restore search → Retry on the market module.
7. Financials → Actuals: opening cash 500, sale 2,000 received, expense 750 paid → closing ₹1,750.00;
   correct the expense to 800 → ₹1,700.00.
8. Sign in as a second account and open the first account's report URL → "Page not found".
9. Without `-Demo` and without keys, run an analysis: research shows "Configuration required", nothing is simulated.
