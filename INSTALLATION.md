# Installation

This guide is written for Windows with PowerShell. macOS and Linux commands follow at the end.
Every local service binds to `127.0.0.1`, so nothing is reachable from other machines.

## 1. Install the prerequisites

| Tool | Version | Where |
|---|---|---|
| Python | 3.13 (3.11 and 3.12 also work; 3.14 is not supported yet) | https://www.python.org/downloads/ — tick **Add python.exe to PATH** |
| Node.js | 22 LTS (20.16 or newer works, with engine warnings) | https://nodejs.org/ |
| Git | any recent version | https://git-scm.com/download/win |

Optional: [uv](https://docs.astral.sh/uv/) (setup uses it when present and downloads Python 3.13 for you).

Open a new PowerShell window after installing and check:

```powershell
py -3.13 --version     # or: python --version
node --version
npm --version
```

## 2. Get the code

```powershell
git clone <your-repository-url> guidai
cd guidai
```

If you received a zip archive instead, extract it and `cd` into the extracted folder.

## 3. Run the setup script

PowerShell blocks unsigned scripts by default. Allow them for the current window only:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\setup.ps1 -Browsers
```

`setup.ps1`:

1. creates `backend\.venv` with Python 3.11–3.13 (via `uv`, the `py` launcher or `python`);
2. installs `backend\requirements-dev.txt` and runs `npm ci` in `frontend`;
3. with `-Browsers`, installs the Playwright Chromium browser for end-to-end tests;
4. creates `.env` from `.env.example` with a generated `DJANGO_SECRET_KEY` and `GUIDAI_ENCRYPTION_KEY`
   (an existing `.env` is never overwritten);
5. migrates the SQLite database (`backend\db.sqlite3`) and loads the reviewed requirements library.

Use `.\setup.ps1 -Python "C:\Path\To\python.exe"` to choose a specific Python.

## 4. Start GuidAI

```powershell
.\start.ps1 -Demo
```

Then open http://127.0.0.1:5173. The script starts four processes and stops them all on Ctrl+C:

| Process | Address |
|---|---|
| Django API (`runserver`) | http://127.0.0.1:8000 (API docs at `/api/docs/`) |
| Background worker (`run_worker`) | runs analyses, revisions and imports |
| Scheduler (`run_scheduler`) | creates due reminders once a minute |
| Vite dev server | http://127.0.0.1:5173 (proxies `/api` to the API) |

Options:

| Option | Effect |
|---|---|
| `-Demo` | Research comes from labelled fixtures ("Demo data"); enables developer tools (search outage simulation, scheduler trigger) and the sandbox accounting connector |
| (no option) | Live mode: research shows "Configuration required" until a search provider is configured |
| `-Built` | Builds the frontend and lets Django serve it at http://127.0.0.1:8000 (no Vite) |
| `-ApiPort 8010 -WebPort 5180` | Use other ports |

To use real providers, edit `.env` (see [ENVIRONMENT_VARIABLES.md](ENVIRONMENT_VARIABLES.md)):

```dotenv
GUIDAI_ENABLE_PAID_CALLS=true
GUIDAI_SEARCH_PROVIDER=brave
GUIDAI_BRAVE_API_KEY=<your key>
GUIDAI_LLM_PROVIDER=openai_compatible
GUIDAI_LLM_BASE_URL=https://api.openai.com/v1
GUIDAI_LLM_API_KEY=<your key>
GUIDAI_LLM_MODEL=<model name>
```

Restart `start.ps1` after changing `.env`. The Account & privacy page shows whether each provider is configured.

## 5. Run the tests

```powershell
.\test.ps1            # backend, frontend and browser tests, with a summary table
.\test.ps1 -SkipE2E   # skip the Playwright tests
.\test.ps1 -Evals     # also run the rule-based AI evaluation
```

See [TESTING.md](TESTING.md) for individual commands.

## macOS and Linux

The PowerShell scripts also run in PowerShell 7 (`pwsh ./setup.ps1`). Without PowerShell:

```bash
cd backend
uv venv --python 3.13 .venv            # or: python3.13 -m venv .venv
uv pip install --python .venv/bin/python -r requirements-dev.txt   # or: .venv/bin/pip install -r requirements-dev.txt
cp ../.env.example ../.env              # then set DJANGO_SECRET_KEY and GUIDAI_ENCRYPTION_KEY
.venv/bin/python manage.py migrate && .venv/bin/python manage.py seed_library
cd ../frontend && npm ci && npx playwright install chromium

# three terminals (add GUIDAI_DEMO_MODE=true GUIDAI_SEARCH_PROVIDER=fixture for demo data):
cd backend && .venv/bin/python manage.py runserver 127.0.0.1:8000
cd backend && .venv/bin/python manage.py run_worker
cd backend && .venv/bin/python manage.py run_scheduler
cd frontend && npm run dev -- --host 127.0.0.1
```

## Docker Compose (PostgreSQL)

Requires Docker Desktop. Set `DJANGO_SECRET_KEY`, `GUIDAI_ENCRYPTION_KEY` and `POSTGRES_PASSWORD`
in `.env`, then:

```powershell
docker compose up --build
```

Open http://127.0.0.1:8000. Compose runs migrations and seeding once, then the API (gunicorn),
worker and scheduler. PostgreSQL publishes no port. Details in [DEPLOYMENT.md](DEPLOYMENT.md).
The Compose setup was written but could not be run on the build machine (no Docker available).

## Troubleshooting

| Symptom | Fix |
|---|---|
| `running scripts is disabled on this system` | Run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` in that window |
| `Python 3.11, 3.12 or 3.13 was not found` | Install Python 3.13, reopen PowerShell, or pass `-Python <path>` |
| `DJANGO_SECRET_KEY must be set when DJANGO_DEBUG is false` | Keep `DJANGO_DEBUG=true` for local use, or set a secret key |
| Port 8000 or 5173 already in use | `.\start.ps1 -ApiPort 8010 -WebPort 5180` |
| `npm ci` fails with an engine or lockfile error | Use Node.js 22 LTS; delete `frontend\node_modules` and rerun setup |
| Browser tests: `Executable doesn't exist` | `.\setup.ps1 -Browsers` (or `npx playwright install chromium` in `frontend`) |
| Research says "Configuration required" | Expected in live mode without keys; use `-Demo` or configure Brave Search |
| Reset the local database | Stop GuidAI, delete `backend\db.sqlite3`, run `.\setup.ps1` again |
