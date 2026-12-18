# Customization guide

Most owner-level changes need no code. After any change, run `.\test.ps1` (or the tests named below).

## Branding and colours

* `frontend/src/styles/tokens.css` — brand colours (`--brand-navy`, `--brand-blue`, `--brand-orange`,
  `--brand-canvas`), semantic colours (`--primary`, `--muted-foreground`, …), radius. Keep text colours
  at 4.5:1 contrast or better; `e2e/accessibility.spec.ts` fails otherwise.
* `frontend/src/components/common/Logo.tsx` — logo mark and wordmark.
* `frontend/public/favicon.svg`, `frontend/index.html` (title and meta description).
* Landing page copy: `frontend/src/pages/Landing.tsx`.

## Labels and wording

* `frontend/src/lib/labels.ts` — module names, analysis goals, status labels, task statuses, phases,
  applicability labels, assumption categories.
* Requirement labels and explanations come from the library (below).

## Briefing questions

`backend/apps/businesses/questions.py` defines the six question groups, follow-ups (for example the
bakery questions about premises size, equipment, capacity and opening hours), quick-reply options and
the "why I ask" text. Field definitions are in `backend/apps/businesses/profile_schema.py`.
Tests: `tests/test_onboarding_api.py`.

Place names used by the extractor are in `backend/apps/agents/business_understanding/gazetteer.py`.

## Prompts

`backend/apps/agents/prompts/*.md`, one file per agent task, versioned in the file name. Copy to a new
version (`.v2.md`), point the agent at it, and run `manage.py run_ai_evals --mode configured` with your
provider before switching. Prompts never decide numbers or requirement labels.

## Thresholds and defaults

`backend/config/guidai_defaults.toml`:

| Section | Controls |
|---|---|
| `[run]` | External call timeout, retries, calls per run, parallel modules |
| `[usage]` | Daily LLM and search calls per user, output token cap |
| `[forecast]` | Minimum consecutive months, moving-average window, backtest months |
| `[requirements]` | Days before a reviewed record is flagged as stale |
| `[finance.scenarios]` | Conservative / moderate / optimistic multipliers |
| `[finance.sensitivity]` | One-at-a-time step |
| `[finance.working_capital]` | Months of fixed costs suggested as a cash reserve |
| `[defaults]` | Reference values exposed as `settings.GUIDAI["DEFAULTS"]`; the new-business form's preselected currency and time zone are set in `NewBusiness.tsx` |

Each section names the tests to rerun. Environment variables override the file.

## Requirements library

`backend/apps/requirements/seed/library_india_ap_food.json` holds each requirement with `key`, `name`,
`kind`, `level` (central, state or local), `country`/`state`/`city`, `activities`, `conditions`,
`evaluator` and `rule_params`, the owner-facing `summary`, `process`, `documents` and `fees_time`, and
the provenance fields `official_url`, `source_url`, `source_title`, `source_publisher`, `reviewed_at`,
`reviewed_by` and `warnings`. Retrieval passages are built from the text fields when the library is
loaded. The applicability logic is in `backend/apps/requirements/rules.py`.

To add or update an entry:

1. Read the official source and record its URL, title and the date you reviewed it.
2. Edit the JSON (passages should quote or closely paraphrase the source).
3. Reload: `backend\.venv\Scripts\python.exe backend\manage.py seed_library` (idempotent).
4. Add a rule in `rules.py` if the label depends on profile facts, and a test in
   `tests/test_requirements_rag.py`.

Entries older than `stale_after_days` carry a re-verify warning, a "Mandatory — verified" label becomes
"Needs confirmation", and owners with review reminders on are notified.

## Demo fixtures

`backend/apps/agents/providers/fixtures/search_fixtures.json` — fictional search results used only in
demo mode. Keep titles starting with "[Demo]" and URLs on `example.org` so they can never be mistaken
for real sources.

## Evaluation dataset

`backend/apps/agents/evaluation/dataset.py` — extraction, classification, calculation, requirement and
roadmap cases. Add a case whenever you change prompts, rules or the extractor.

## Adding a currency or time zone

`frontend/src/pages/app/NewBusiness.tsx` exports the selectable `CURRENCIES` and `TIMEZONES` (also used by
business settings);
`backend/apps/common/money.py` (`SUPPORTED_CURRENCIES`, `CURRENCY_SYMBOLS`) validates them.
