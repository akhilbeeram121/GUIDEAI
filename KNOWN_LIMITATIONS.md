# Known limitations

## Blocked or unverified

| Item | Status | What is needed |
|---|---|---|
| Live LLM calls (extraction, synthesis, explanations, plans) | **Blocked** — implemented and tested through a mocked HTTP transport (httpx), never run against a real provider | An API key: set `GUIDAI_ENABLE_PAID_CALLS=true`, `GUIDAI_LLM_PROVIDER=openai_compatible`, key, model; then run `manage.py run_ai_evals --mode configured` |
| Live web search (Brave) | **Blocked** — request and response handling tested with mocked responses only | `GUIDAI_BRAVE_API_KEY` and `GUIDAI_SEARCH_PROVIDER=brave` |
| Live accounting connector | **Blocked** — only the sandbox test adapter exists | Owner chooses a provider with a sandbox; an adapter is added behind the same preview/commit flow |
| PostgreSQL | **Untested here** — migrations are database-neutral; CI runs the suite on PostgreSQL 16 | Run CI or `DATABASE_URL=postgres://… pytest` |
| Docker image and Compose | **Untested here** — no Docker on the build machine; CI has a Compose smoke test | `docker compose up --build` |
| GitHub Actions workflow | **Not run** — the repository was not pushed | Push the repository; the workflow runs on push and pull requests |
| Windows | Scripts verified with PowerShell 7.7 on macOS, not on a Windows machine | Run `setup.ps1`, `start.ps1`, `test.ps1` on Windows |
| Browsers other than Chromium | Not tested | Add Firefox/WebKit projects to `playwright.config.ts` |

## By design

* **Research quality depends on the search provider.** Without one, market and competitor modules
  report "Configuration required"; demo fixtures are fictional and labelled "Demo data".
* **Requirements coverage is India-first**: national rules plus Andhra Pradesh state and municipal
  guidance for food businesses. Other states and sectors get conditional or "needs confirmation"
  labels and an explicit coverage gap. Labels are decision support, not legal advice.
* **Without an LLM**, market findings are direct source excerpts, follow-up answers are templated from
  saved data, and the roadmap comes from the deterministic planner.
* **Notifications are in-app only.** No email, SMS or push delivery.
* **Single owner per workspace.** Teams, roles and sharing are out of scope (PRD §28 backlog).
* **Forecasting** needs 12 consecutive complete months in one currency and uses a simple moving
  average; it is suppressed when it does not beat the baseline.
* **Currency conversion is not performed.** Each business has one currency; mixed-currency records are rejected.
* **The job queue polls the database.** Suitable for a single server or a few workers; a high-volume
  deployment would move to a message broker.
* **Uploaded CSV files are processed in memory** (no file storage); very large files should be split.

## Known rough edges

* The PDF uses ReportLab's built-in fonts; the ₹ sign is written as "Rs." in the PDF only.
* Charts are drawn with Recharts and summarised in accessible tables or labels; screen-reader users
  get the table, not the chart.
* The development server prints engine warnings on Node.js 20 for a few test tools.
