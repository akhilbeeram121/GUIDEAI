# Environment variables

GuidAI reads variables from the process environment, then from `backend/.env` and the repository
root `.env` (process values win). Start from `.env.example`; `setup.ps1` copies it and generates the
keys. An empty value (`NAME=`) means "not set". Values in `backend/config/guidai_defaults.toml` are
the defaults for the tunable limits below; an environment variable overrides the file.

## API keys you may need

| Purpose | Variables | Needed for | Without it |
|---|---|---|---|
| Web search | `GUIDAI_SEARCH_PROVIDER=brave`, `GUIDAI_BRAVE_API_KEY` | Live market and competitor research | Those modules show "Configuration required" (or labelled demo data with `GUIDAI_DEMO_MODE=true`) |
| Language model | `GUIDAI_LLM_PROVIDER=openai_compatible`, `GUIDAI_LLM_API_KEY`, `GUIDAI_LLM_MODEL`, `GUIDAI_LLM_BASE_URL` | LLM-assisted extraction, research synthesis, explanations and plans | Rule-based extraction, source excerpts and the deterministic planner |
| Both | `GUIDAI_ENABLE_PAID_CALLS=true` | Any paid call at all | Paid providers stay disabled even when keys are set |

No key is needed for finance, requirements, roadmap, tasks, records, imports, reminders or forecasting.
Any OpenAI-compatible endpoint works (OpenAI, Azure OpenAI with a compatible base URL, local servers
such as Ollama or vLLM).

## Core

| Variable | Default | Description |
|---|---|---|
| `DJANGO_DEBUG` | `false` | `true` for local development only. Enables the development fallback secret and, with demo mode, developer tools |
| `DJANGO_SECRET_KEY` | — | Required when `DJANGO_DEBUG=false`; the app refuses to start without it |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1,[::1],testserver` | Comma-separated host names |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000,http://127.0.0.1:8000` | Origins allowed to submit forms with the CSRF token |
| `DATABASE_URL` | SQLite `backend/db.sqlite3` | For example `postgres://user:password@host:5432/guidai` |
| `DATABASE_CONN_MAX_AGE` | `0` | Persistent connection lifetime in seconds |
| `GUIDAI_SQLITE_PATH` | `db.sqlite3` | SQLite file name inside `backend/` when `DATABASE_URL` is empty |
| `GUIDAI_ENCRYPTION_KEY` | derived from the secret key | Fernet key for stored integration credentials. Set it in production; rotating the secret key otherwise makes stored credentials unreadable |
| `GUIDAI_FRONTEND_DIST` | `frontend/dist` | Built SPA served by Django |
| `GUIDAI_CORS_ALLOWED_ORIGINS` | empty | Only for a frontend on a different origin; credentialed CORS is allowed for these origins only |
| `GUIDAI_LOG_LEVEL` | `INFO` | Log level |

## Security (applied when `DJANGO_DEBUG=false`)

| Variable | Default | Description |
|---|---|---|
| `GUIDAI_SECURE_COOKIES` | `true` | Secure session and CSRF cookies (set `false` only for plain-HTTP local Compose) |
| `GUIDAI_SSL_REDIRECT` | `true` | Redirect HTTP to HTTPS (expects `X-Forwarded-Proto` from the proxy) |
| `GUIDAI_HSTS_SECONDS` | `31536000` | HSTS max age |
| `GUIDAI_SESSION_AGE_SECONDS` | `1209600` (14 days) | Session lifetime |
| `GUIDAI_THROTTLE_AUTH` / `_ANALYSIS` / `_CHAT` / `_IMPORT` / `_EXPORT` | `30/min`, `30/hour`, `120/hour`, `60/hour`, `20/hour` | Per-user rate limits |

## Providers

| Variable | Default | Description |
|---|---|---|
| `GUIDAI_ENABLE_PAID_CALLS` | `false` | Master switch for LLM and search calls |
| `GUIDAI_LLM_PROVIDER` | `none` | `none` or `openai_compatible` |
| `GUIDAI_LLM_BASE_URL` | `https://api.openai.com/v1` | Chat-completions base URL |
| `GUIDAI_LLM_API_KEY` / `GUIDAI_LLM_MODEL` | — | Key and model name |
| `GUIDAI_LLM_RESPONSE_FORMAT` | `json_object` | `json_object`, `json_schema` or `none` (for endpoints without structured output) |
| `GUIDAI_LLM_TEMPERATURE` | `0.2` | Sampling temperature |
| `GUIDAI_LLM_MAX_TOKENS` | `1800` | Output token cap per call |
| `GUIDAI_LLM_FALLBACK_PROVIDER`, `_FALLBACK_BASE_URL`, `_FALLBACK_API_KEY`, `_FALLBACK_MODEL` | `none` | Optional second provider tried when the first fails |
| `GUIDAI_SEARCH_PROVIDER` | `none` | `none`, `brave`, or `fixture` (demo mode only) |
| `GUIDAI_BRAVE_API_KEY` | — | Brave Search API key |
| `GUIDAI_BRAVE_ENDPOINT` | Brave web search URL | Override for testing |
| `GUIDAI_SEARCH_COUNTRY` | `IN` | Search market |
| `GUIDAI_SEARCH_RESULTS_PER_QUERY` / `GUIDAI_SEARCH_MAX_QUERIES_PER_MODULE` | `8` / `3` | Search breadth |
| `GUIDAI_FETCH_ALLOWED_DOMAINS` | official Indian government domains | Domains the fetcher may read |
| `GUIDAI_FETCH_MAX_BYTES` / `GUIDAI_FETCH_MAX_REDIRECTS` | `1500000` / `3` | Fetch limits |

## Limits (defaults from `guidai_defaults.toml`)

| Variable | Default | Description |
|---|---|---|
| `GUIDAI_EXTERNAL_CALL_TIMEOUT_SECONDS` | `30` | Per external call |
| `GUIDAI_TRANSIENT_RETRIES` | `1` | Retries for timeouts and 5xx |
| `GUIDAI_MAX_EXTERNAL_CALLS_PER_RUN` | `10` | Call budget per analysis run |
| `GUIDAI_PARALLEL_MODULES` | `true` | Run independent modules in parallel |
| `GUIDAI_DAILY_LLM_CALLS_PER_USER` / `GUIDAI_DAILY_SEARCH_CALLS_PER_USER` | `200` / `100` | Daily quotas (UTC day) |
| `GUIDAI_FORECAST_MIN_MONTHS` / `_WINDOW` / `_BACKTEST_MONTHS` | `12` / `3` / `3` | Forecast eligibility and method |
| `GUIDAI_REQUIREMENTS_STALE_DAYS` | `90` | Library entries older than this are flagged for review |
| `GUIDAI_DEFAULTS_FILE` | `backend/config/guidai_defaults.toml` | Alternative defaults file |

## Background processing and demo mode

| Variable | Default | Description |
|---|---|---|
| `GUIDAI_JOBS_EAGER` | `false` | Run jobs synchronously (tests) |
| `GUIDAI_WORKER_POLL_SECONDS` | `1.0` | Worker poll interval |
| `GUIDAI_WORKER_STALE_LOCK_SECONDS` | `900` | Reclaim jobs locked longer than this |
| `GUIDAI_SCHEDULER_INTERVAL_SECONDS` | `60` | Scheduler loop interval |
| `GUIDAI_DEMO_MODE` | `false` | Allow labelled fixture search; with `DJANGO_DEBUG=true` also enables developer tools |
| `GUIDAI_ENABLE_SANDBOX_CONNECTOR` | `true` when debugging or testing | Show the sandbox accounting connector (test adapter) |
| `GUIDAI_TESTING` | `false` | Force test settings outside pytest |

## Frontend, end-to-end tests and Compose

| Variable | Default | Used by |
|---|---|---|
| `GUIDAI_BACKEND_URL` | `http://127.0.0.1:8000` | Vite dev proxy target |
| `GUIDAI_FRONTEND_PORT` | `5173` | Vite port |
| `GUIDAI_E2E_BACKEND_PORT` / `GUIDAI_E2E_FRONTEND_PORT` | `8100` / `5174` | Playwright's isolated servers |
| `GUIDAI_PYTHON` | `backend/.venv` Python | Python used by Playwright to start the backend |
| `POSTGRES_PASSWORD` | — (required) | `docker-compose.yml` database password |
| `GUIDAI_HTTP_PORT` | `8000` | Port Compose publishes on 127.0.0.1 |
