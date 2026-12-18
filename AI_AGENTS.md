# AI agents

GuidAI has six specialist agents and an orchestrator (`backend/apps/agents/`). Agents are pure: they
receive a context (confirmed profile, saved inputs, earlier module outputs, a call budget) and return
a validated result. They never read or write the database, which makes them safe to run in parallel
and impossible to point at another business. The orchestrator persists their results.

Language models are optional. Everything that decides a number, a requirement label or a plan
structure is deterministic and tested; an LLM may extract, summarise or explain, and its output is
accepted only after validation.

## The agents

| Agent | Output schema | Prompt | Depends on | Required inputs | Missing data behaviour |
|---|---|---|---|---|---|
| Business Understanding | `business_understanding.v1` | `business_understanding.extract.v1` | — | owner's message, history, current profile | Missing activity blocks analysis; other gaps become the next question |
| Market Research | `market_analysis.v1` | `market_research.synthesis.v1` | Business Understanding | activity, products, location (optional) | No search provider → failed with an explicit unavailable state; no location → national context only, local demand listed as a gap |
| Competitor Intelligence | `competitor_analysis.v1` | `competitor_intelligence.extract.v1` | Business Understanding | activity, city, products (optional) | No location → needs input; no sources → owner-added competitors only, gaps disclosed |
| Financial Feasibility | `financial_analysis.v1` | `deterministic.v1` (no LLM) | Business Understanding | price, variable cost, volume, fixed costs, startup costs (optional) | Missing price or cost → needs input with the exact question; missing volume or fixed costs → partial |
| Business Requirements | `business_requirements.v1` | `business_requirements.explain.v1` | Business Understanding | activity, country/state, premises, team size, channels | Missing jurisdiction → local guidance paused; outside verified coverage → partial with the gap named |
| Strategy & Roadmap | `business_roadmap.v1` | `strategy_roadmap.plan.v1` | all of the above | validated profile, a goal, available outputs | Missing analyses become "collect evidence" tasks that reference the gap |

The same contracts are served at `GET /api/agents/`.

### Business Understanding

* `extractor.py` — rule-based extraction that always runs: activity taxonomy (`gazetteer.py` for
  places), products, location, budget, premises, team, stage, goals, customers, channels, business and
  revenue models. Each fact keeps the quote it came from.
* Numbers are parsed deterministically (`apps/finance/parsing.py`); the LLM never provides amounts.
* When an LLM is configured its facts are accepted only if the quoted text appears in the owner's
  message. Conflicts (for example two budgets) produce a clarification question.
* `onboarding.py` picks the next question: six groups in order, skipping known facts, then
  activity-specific follow-ups (a bakery with a shop is asked about size, equipment, capacity, hours
  and unit costs). A question is never asked twice except through "Back / edit".

### Market Research

Runs up to three searches, keeps sources with title, URL, publisher, access date, confidence and
geographic relevance, and labels each finding as a sourced fact, estimate or hypothesis. Without an LLM
the findings are direct source excerpts and the report says so. Market size is omitted unless a
traceable figure exists.

### Competitor Intelligence

Extracts only what a source states (products, prices, channels, positioning); everything else is
"Unknown". Directory pages become leads, not competitor facts. Owner-added competitors are labelled
"Added by you". An LLM extraction is rejected if it cites text that is not in the source.

### Financial Feasibility

Pure `Decimal` functions in `apps/finance/calculations.py`: contribution per unit and margin, revenue,
total contribution, operating profit, break-even units (rounded up) and revenue, gross margin,
wastage-adjusted cost, scenarios (multipliers in `config/guidai_defaults.toml`), one-at-a-time
sensitivity, startup funding gap with a labelled cash reserve assumption, multi-product portfolio and
cash flow. Every metric carries its formula and inputs; unavailable metrics carry a reason.

### Business Requirements

Deterministic rules (`apps/requirements/rules.py`) over a reviewed library of official sources
(`apps/requirements/seed/library_india_ap_food.json`, reviewed 2026-12-18): FSSAI registration or
licence tiers, GST thresholds (labelled conditional), Udyam, EPF and ESI headcount rules, Legal
Metrology for packaged goods, Andhra Pradesh shops and establishments, municipal trade licence and
the PMFME scheme. Labels: mandatory — verified, conditional, recommended, needs confirmation, not
applicable based on current information. Entries older than 90 days are downgraded and flagged for
review. Retrieval is BM25 over reviewed passages; when nothing matches, a coverage gap is returned.

### Strategy & Roadmap

`planner.py` builds 30/60/90-day tasks from requirements, calculations, findings and goals. Every task
has a priority, due window, success criterion and source references; dependencies are checked for
cycles. An LLM plan is accepted only if `validate_plan` passes (grounded references, valid windows,
no cycles). The first plan is approved automatically; revisions stay proposed until the owner approves
or rejects them, and completed tasks are preserved.

## Orchestrator

`orchestrator.py`: routing decision (logged), dependency order, parallel independent modules, per-run
call budget (`GUIDAI_MAX_EXTERNAL_CALLS_PER_RUN`), per-call timeout and one transient retry,
schema validation, persistence, report building, retries that keep successful work, 24-hour reuse of
research for the same profile version, and quick finance runs for chat.

## Providers (`apps/agents/providers/`)

| Adapter | Behaviour |
|---|---|
| `llm.py` | `openai_compatible` chat completions with JSON output; invalid JSON is retried once with the validation error, then the module falls back to rules; optional fallback provider; per-user daily quota; usage recorded in `agents_providerusage` |
| `search.py` | `brave` (live), `fixture` (only with `GUIDAI_DEMO_MODE=true`; titles start with "[Demo]", URLs on example.org) or `none` |
| `fetcher.py` | Fetches pages only from allowlisted official domains, limits size and redirects, strips scripts |

Paid calls are off unless `GUIDAI_ENABLE_PAID_CALLS=true`. In live mode a missing provider is reported
as "not configured"; fixtures are never substituted.

## Prompts and schemas

Prompts are versioned Markdown files in `backend/apps/agents/prompts/` (`<agent>.<task>.v1.md`); the
version is stored on each execution. Output schemas are Pydantic models in `schemas.py`. To change a
prompt, copy it to `.v2.md`, update the reference, and run the evaluation suite.

## Evaluation

`python manage.py run_ai_evals --mode rules|configured` runs the dataset in
`apps/agents/evaluation/dataset.py`: extraction, question quality, classification, calculations,
requirements, roadmap, consistency and robustness. Reports are written to `backend/eval_reports/`.
`configured` mode uses the configured LLM and is reported as blocked when no credentials exist.
Latest rules-mode result: 189 passed, 0 failed, 7 not run (cases that need a live LLM).
