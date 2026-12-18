# Decisions

Each entry records a choice made where the PRD left room, or where a constraint forced a change.
Format: decision — reason — consequence.

## Process

1. **All three phases built in one pass.** The PRD asks for approval between phases; the owner
   overrode this. Each phase was still verified with its §27 checks before moving on, and the
   evidence is recorded in TEST_RESULTS.md and REQUIREMENT_TRACEABILITY.md.

## Platform and versions

2. **Django 5.2 LTS, not 6.x** — DRF and drf-spectacular support, three-year security support.
3. **Python 3.13 (3.11–3.13 supported)** — the build machine's Python 3.14 is newer than several pinned
   wheels; the venv was created with uv.
4. **React Router 7.18, not 8** — v8 requires Node.js ≥ 22.22; the build machine had Node 20.16.
5. **Vitest 4** — Vitest 3.2 pulled in tinypool/@vitest/mocker versions with critical advisories.
6. **@testing-library/jest-dom 6.9 and ESLint 10** — jest-dom 8 needs Node 22; ESLint 9 is deprecated.
7. **Node.js 22 LTS for CI and Docker** — some dev tools declare Node ≥ 20.19/22.12; Node 20.16 works
   locally with engine warnings.
8. **shadcn-style components written by hand on the unified `radix-ui` package** — the shadcn CLI was
   not used, so components are plain source files in `frontend/src/components/ui/`.

## Security and data

9. **Session authentication with CSRF instead of JWT** — PRD §30 suggests same-origin sessions; no
   tokens in browser storage. A custom authentication class returns 401 instead of DRF's 403.
10. **404 for other owners' objects** — avoids confirming that an ID exists (PRD §27.3 step 5).
11. **Agents never touch the database** — prevents cross-business access through prompts and makes
    parallel execution safe; the orchestrator persists results.
12. **Fernet encryption for integration credentials**, key from `GUIDAI_ENCRYPTION_KEY`, deleted on disconnect.
13. **Profile versions, reports and roadmap versions are immutable** — later changes create new
    versions; old reports are marked stale rather than rewritten.

## AI and evidence

14. **Rules first, LLM optional.** The rule-based extractor always runs. LLM facts are accepted only
    when their quote appears in the owner's text; numbers always come from the deterministic parser.
15. **No silent substitution.** LLM and search are off unless `GUIDAI_ENABLE_PAID_CALLS=true` and a
    provider is configured; live mode reports "not configured". Fixture search works only with
    `GUIDAI_DEMO_MODE=true`, every fixture title starts with "[Demo]", URLs are on example.org, and the
    UI shows a "Demo data" badge wherever such evidence is used.
16. **Provider-independent LLM adapter** — one OpenAI-compatible client covers most hosted and local
    models; a fallback provider is optional.
17. **Requirements are decided by rules over a curated library**, sources reviewed on 2026-12-18
    (FSSAI, GST Council, EPF, ESI, Udyam, Legal Metrology, AP labour, CDMA, PMFME). The LLM may only
    explain. Coverage is India / Andhra Pradesh / food first; other places get an explicit coverage gap.
18. **BM25 lexical retrieval instead of embeddings** — no vector database, no paid embedding API, and
    deterministic results over a small reviewed corpus.
19. **Finance uses `Decimal` end to end**; rounding happens only for display; break-even units round up.
20. **Deterministic roadmap planner**; an LLM plan is used only if `validate_plan` accepts it. The first
    plan is approved automatically; revisions wait for the owner.
21. **Market and competitor results are reused for 24 hours** for the same profile version to limit cost.

## Architecture

22. **Database-backed job queue instead of Celery/Redis** (PRD §19.2 allows it). Jobs are claimed with a
    conditional UPDATE, work on SQLite and PostgreSQL, and keep Windows setup to Python and Node.
    The job row is written in the same transaction as the run (an `on_commit` hook never fired in tests).
23. **ReportLab for PDF** — pure Python, works on Windows without system libraries (WeasyPrint needs GTK).
24. **Sandbox accounting connector as the read-only integration** — no provider sandbox was selected by
    the owner, so live verification is blocked (PRD §27.5 step 2 allows a fake adapter).
25. **Forecast method**: mean of the previous three months, shown only if its mean absolute error over
    the last three months beats the previous-month baseline; ties are suppressed. Thresholds live in
    `guidai_defaults.toml`.

## User interface

26. **Button colour `#0066D6`** instead of `#0078FF` — 5.4:1 contrast with white text; `#0078FF` stays for
    focus rings, charts and large elements.
27. **Text-safe orange `#A85400`** for small orange text on light backgrounds (the brand orange `#FF8A00`
    is 2.3:1) and **secondary text `#5F6B7D`** (a slightly deeper `#64748B`) so it passes 4.5:1 on tinted
    panels. Found by the axe-core checks.
28. **One question at a time in the briefing, with quick replies, "Not sure" and "Back / edit"** — matches
    PRD §8 and keeps unknowns explicit.
29. **The app reopens the last active business once per browser session**; afterwards the business list
    is shown, so owners with several businesses can still choose.

## Delivery

30. **No automatic push to GitHub.** The workspace's standing git rules forbid an agent from pushing or
    adding remotes; the repository is committed locally and the push command is documented for the owner.
