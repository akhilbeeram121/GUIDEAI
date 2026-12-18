# Test results

Run on 2026-12-18/19 (IST) on macOS 26.7 (Apple silicon), Python 3.13.7, Node.js 20.16.0, Chromium
(Playwright 1.66.1), PowerShell 7.7.1, with `.\test.ps1 -Evals` plus the checks listed below.
Research ran on labelled demo fixtures and mocked HTTP transports; no live provider was called.

## Summary

| Suite | Command | Result |
|---|---|---|
| Backend lint | `ruff check .` | Pass (0 findings) |
| Migrations complete | `manage.py makemigrations --check --dry-run` | Pass (no changes) |
| Backend tests | `pytest` (SQLite) | **139 passed**, 0 failed |
| AI evaluation, rules mode | `manage.py run_ai_evals --mode rules` | **189 passed**, 0 failed, 7 not run (need a live LLM) |
| Frontend type check | `npm run typecheck` | Pass |
| Frontend lint | `npm run lint` (ESLint 10) | Pass (0 problems) |
| Frontend unit tests | `npm run test` (Vitest 4) | **75 passed** in 9 files |
| Frontend build | `npm run build` | Pass |
| End-to-end | `npx playwright test` (Chromium) | **22 passed**, 0 failed, 0 flaky |
| Accessibility | axe-core WCAG 2.1 A/AA in the E2E suite | 0 violations on 3 public pages, 20 workspace pages, tabs and a dialog |
| OpenAPI | `manage.py spectacular --validate` | Valid; 103 operations; 3 enum-naming warnings (cosmetic) |
| Deploy checks | `manage.py check --deploy` with production settings | Only `security.W021` (HSTS preload, left to the owner) |
| Production settings smoke test | gunicorn on 127.0.0.1 with `DJANGO_DEBUG=false` | Health 200, SPA routes 200, static files 200, API docs 200, unauthenticated API 401, security headers present |
| `setup.ps1` | PowerShell 7.7.1 | Pass: venv, dependencies, `.env` with generated keys (UTF-8, no BOM), migrations, library |
| `start.ps1 -Demo` | PowerShell 7.7.1 | Pass: API and web on 127.0.0.1 only, health 200, SPA and proxied API reachable, all processes stopped on Ctrl+C |
| `test.ps1 -Evals` | PowerShell 7.7.1 | Pass: all nine steps |
| `npm ci` | npm 10.8.1 and 10.9.4 | Pass (after repairing the lockfile) |

AI evaluation by category (rules mode): extraction 50, question quality 17, classification 11,
calculations 23, requirements 19, roadmap 21, consistency 13, robustness 35 passed; 7 robustness cases
("live LLM extraction") not run because no LLM is configured. Report: `backend/eval_reports/`.

## Not run

| Check | Reason |
|---|---|
| Live LLM (`run_ai_evals --mode configured`) | No API key; the command reports the run as blocked |
| Live Brave Search | No API key |
| Live accounting connector | No provider sandbox selected; sandbox test adapter used |
| PostgreSQL | Not installed on the build machine; CI runs the suite on PostgreSQL 16 |
| Docker image and Compose | Docker not installed; CI includes a Compose smoke test |
| GitHub Actions | Repository not pushed |
| Windows PowerShell 5.1 / a Windows machine | Scripts were run with PowerShell 7 on macOS only |
| Firefox and WebKit | Only Chromium is configured |

## End-to-end tests (22)

| Spec | Test | Result |
|---|---|---|
| accessibility | public pages pass automated WCAG 2.1 A/AA checks | Pass |
| accessibility | workspace pages pass automated WCAG 2.1 A/AA checks | Pass |
| accessibility | keyboard: skip link, dialogs trap and return focus | Pass |
| accessibility | mobile: pages fit a phone screen and the navigation drawer works | Pass |
| auth | registration validates input, session survives reload, logout ends it | Pass |
| auth | duplicate registration is rejected with a field error | Pass |
| auth | login page signs an existing owner in | Pass |
| bakery-journey | pre-launch bakery: briefing, correction, analysis, report, tasks, revision and PDF | Pass |
| daily-operations | chat: contribution per loaf runs only the finance specialist and keeps context | Pass |
| daily-operations | actual records: cash flow from received sales and paid expenses, then a correction | Pass |
| daily-operations | multiple businesses: resume a draft, switch, isolated weekly plan, circular dependencies rejected | Pass |
| daily-operations | account isolation, data export and account deletion | Pass |
| phase3 | reminders fire once at 09:00 local time and stop after opting out | Pass |
| phase3 | CSV import and a read-only sandbox connector | Pass |
| phase3 | forecasting: ineligible, shown when it beats the baseline, suppressed on a tie | Pass |
| profiles | home-based handmade products | Pass |
| profiles | existing service business with declining sales | Pass |
| profiles | online D2C seller | Pass |
| profiles | incomplete business profile (through the UI) | Pass |
| recovery-and-revisions | search outage: finance survives, gaps disclosed, retry keeps successful work | Pass |
| recovery-and-revisions | roadmap revisions: reject, approve, compare, export | Pass |
| recovery-and-revisions | competitors saved and removed; library review dates and coverage gaps | Pass |

The twenty required flows map to these tests: registration and login/logout (auth), business
creation, onboarding, profile correction, analysis, research results and limitations, financial
calculations, roadmap, saved reports, tasks and PDF export (bakery-journey), multiple businesses,
sales and expenses, account isolation and reload persistence (daily-operations, bakery-journey),
notifications, integrations and forecasting eligibility (phase3), error recovery
(recovery-and-revisions).

## PRD §27 scenarios: expected and actual

| Scenario | Expected | Actual | Result |
|---|---|---|---|
| §27.3.1 bakery briefing | Skips known facts, asks missing ones, unknowns blank; budget corrected to ₹1,80,000 survives refresh | Location/budget skipped, stage asked; "Not sure" → Unknown; ₹1,80,000 after reload | Pass |
| §27.3.2 contribution per loaf | ₹20, 50%; no research/licensing/planning call; 50 loaves, ₹805 → ₹2,000, ₹1,000, ₹195, 41 loaves | Exactly these; routed to Business Understanding + Financial Feasibility; no analysis run created | Pass |
| §27.3.3 edge cases | Variable cost ₹40 → zero contribution, no finite break-even; missing cost → question; zero revenue → gross margin unavailable; Decimal | Matches in unit, API and browser tests | Pass |
| §27.3.4 all sections, search failure, retry | Sources support claims; finance survives; gaps disclosed; retry keeps successful work | Sources linked with access dates; market failed with an explicit message; finance completed; retry → attempt 2, finance untouched, new report version | Pass (fixtures) |
| §27.3.5 plan and isolation | Days 1–30/31–60/61–90 with priorities, dependencies, measurable tasks; another owner gets 404 | Three windows with success criteria; 404 for report, PDF and business | Pass |
| §27.4.1 second business | Resume draft, edit, switch; weekly plan only from active business; block reason persists; cycles rejected | All observed | Pass |
| §27.4.2 cash flow | ₹1,250 net, ₹1,750 closing; exclusions; mixed currency rejected; correction → ₹1,700 | All observed | Pass |
| §27.4.3 revisions | Reject keeps plan; approve preserves completed tasks; differences; both versions to PDF | All observed; PDF text checked for currency, dates, evidence, warnings, assumptions | Pass |
| §27.4.4 competitors, library, providers | Removed competitor kept in old reports; library search with review date; coverage gap; unavailable provider state | All observed ("Configuration required") | Pass |
| §27.4.5 export and deletion | Export; deletion revokes sessions and data; other account works | All observed | Pass |
| §27.5.1 reminders | 09:00 local twice → one reminder; disabled → none; stale records flagged | All observed (stale flag in backend test) | Pass |
| §27.5.2 imports | Required columns, preview, line errors, confirmed writes only, duplicates once, changes flagged, read-only connector, disconnect clears credentials | All observed with the sandbox test adapter | Pass (live provider: Blocked) |
| §27.5.3–4 forecasting | 12 consecutive months; ₹100/₹200 × 6 → ₹66.67 vs ₹100, forecast ₹166.67; flat series suppressed | All observed | Pass |
| §26.2 five profiles | Each profile handled without invention | Backend scenario tests and browser tests pass for all five | Pass |

## Defects found and fixed during verification

| Defect | Found by | Fix | Regression test |
|---|---|---|---|
| Going back in the briefing skipped the unanswered question | Browser journey | Un-mark the pending question on "back" | `test_back_requeues_the_unanswered_question` |
| "Bread sells for ₹40…" became product names | Browser journey | Money words excluded from products | `test_price_sentences_are_not_read_as_products` |
| UI kept the old session after login/registration/sign-out | Browser auth tests | Keep the session query when clearing caches | `useAuth.test.tsx` |
| Cash flow returned 500 for a new business | Browser cash-flow test | Decimal opening balance | `test_cash_flow_for_a_new_business_has_zero_opening_cash` |
| Chat page crashed after a reply | Browser chat test | Effects never return values | covered by `daily-operations.spec.ts` |
| Last draft not reopened under StrictMode | Browser multi-business test | No side effects during render | `AppHome.test.tsx` |
| "How many loaves of loaf", "Break-even loafs", "1500.0000 loafs" | Browser chat and report screenshots | Pluralisation and quantity formatting | `test_unit_labels_and_quantities_read_naturally`, `test_missing_volume_question_does_not_repeat_the_unit` |
| Empty `DATABASE_URL=` crashed startup | `setup.ps1` | Empty env values mean "unset" | `test_config_env.py` |
| WCAG contrast, names, list structure, focus | axe-core and keyboard tests | Tokens, labels, markup, focus handling | `accessibility.spec.ts` |
| PDF showed raw keys, "INR INR" and broke on "&" | New PDF content test | Labels, single currency marker, escaping | `test_pdf_contents_currency_labels_evidence_warnings_assumptions_and_roadmap` |
| `npm ci` rejected the lockfile | CI preparation | Lockfile repaired | `npm ci` with npm 10.8.1 and 10.9.4 |

## Screenshots

Captured by the browser tests in `docs/screenshots/`: landing, registration validation, briefing,
profile review, analysis run, report market/financials/requirements/competitors, tasks, roadmap
revision, overview, chat contribution, cash flow, businesses list, search outage run, notifications,
CSV preview, forecast, mobile overview and mobile navigation (21 images).
