# Changelog

All notable changes to GuidAI. Dates use the build machine's calendar.

## 1.0.0 — 2026-12-18

First complete release: all three PRD phases (FR-001–FR-022).

### Phase 1 — first report
* Email accounts with session authentication and CSRF; private business workspaces with stable IDs.
* Conversational briefing: six question groups, multi-fact answers, skipping known facts, quick replies,
  "Not sure", "Back / edit", conflict questions, activity-specific follow-ups.
* Profile review with provenance and corrections; immutable confirmed versions.
* Six specialist agents and an orchestrator with logged routing, parallel modules, budgets, retries and
  24-hour research reuse; market and competitor findings with sources; deterministic finance; labelled
  requirements from a reviewed official library with BM25 retrieval; grounded 30/60/90-day roadmap.
* Versioned report snapshots with evidence, warnings and assumptions.

### Phase 2 — daily operations
* "Ask GuidAI" follow-up chat that routes to only the needed specialists and cites saved data.
* Task tracking with statuses, block reasons, due windows and dependency cycle checks.
* Sales and expense records, opening cash and cash flow (actuals only), what-if calculator.
* Roadmap revision proposals that the owner approves or rejects; completed tasks preserved.
* PDF export, report comparison, multiple businesses, account export and deletion.

### Phase 3 — reminders, imports and forecasts
* Opt-in in-app reminders in the business's time zone (task digest, weekly review, requirement review).
* CSV import with preview, line errors, duplicate prevention and change review; read-only sandbox
  accounting connector with encrypted credentials and disconnect.
* Monthly trends and a next-month forecast shown only when it beats the previous-month baseline.

### Tooling
* Backend pytest suite, frontend Vitest suite, Playwright end-to-end suite with axe-core checks,
  rule-based AI evaluation.
* `setup.ps1`, `start.ps1`, `test.ps1`; Dockerfile and Docker Compose with PostgreSQL; GitHub Actions CI.

### Fixed during verification
* Going back in the briefing skipped the question that was on screen.
* Price sentences ("Bread sells for ₹40…") were read as product names.
* Sign-in, registration and sign-out did not update the session in the UI until a reload.
* The cash-flow view failed for a business without a saved opening balance.
* The chat page could crash after a reply (`scrollIntoView` returned a promise to React).
* Reopening the last draft business did not work under React StrictMode.
* Finance questions said "loaves of loaf"; units were pluralised as "loafs".
* An empty `DATABASE_URL=` in `.env` stopped the app from starting.
* Colour contrast, accessible names, definition lists, skip-link focus and dialog focus return (WCAG AA).
* The npm lockfile was inconsistent, so `npm ci` failed.
