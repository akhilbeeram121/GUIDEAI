# API documentation

The browser app uses this API; it can also be scripted. The machine-readable OpenAPI 3 schema is
`docs/openapi.yml`. With the server running, interactive docs are at `/api/docs/` (Swagger UI) and
`/api/redoc/`, and the live schema at `/api/schema/`.

## Conventions

* **Base path:** `/api/`. JSON in and out, except PDF/JSON downloads and CSV uploads (multipart).
* **Authentication:** Django session cookie. Call `GET /api/auth/csrf/` once, then send the
  `csrftoken` cookie value as `X-CSRFToken` on every POST, PUT, PATCH and DELETE.
* **Envelope:** every JSON response is

  ```json
  {"request_id": "…", "status": "success", "data": {…}, "warnings": [], "errors": []}
  ```

  On failure `status` is `"error"` and `errors` holds `{code, message, field?}` items.
  Send `X-Request-ID` to correlate logs; it is echoed back.
* **Ownership:** an object that does not exist *or belongs to another owner* returns **404**.
* **Status codes:** 200, 201 (created), 202 (analysis accepted), 400 (validation; `field` names the
  input), 401 (not signed in), 404, 409 (conflict, for example a reused `Idempotency-Key` with a
  different payload or committing an import twice), 429 (throttled; `retry_after_seconds`).
* **Money** is returned as decimal strings (`"1750.00"`); dates as ISO 8601; timestamps in UTC.

## A typical flow

```http
GET  /api/auth/csrf/
POST /api/auth/register/                 {"email": "owner@example.com", "password": "…", "full_name": "Asha"}
POST /api/businesses/                    {"name": "Sweet Crust Bakery", "currency": "INR", "timezone": "Asia/Kolkata"}
GET  /api/businesses/{id}/onboarding/    → conversation id, next question, progress, facts
POST /api/conversations/{conversation_id}/messages/   {"content": "I want to start a bakery in Vijayawada …"}
POST /api/conversations/{conversation_id}/messages/   {"answer": {"field": "stage", "value": "pre_launch"}}
POST /api/conversations/{conversation_id}/messages/   {"action": "unknown"}      (or "back")
PATCH /api/businesses/{id}/              {"facts": {"budget.amount": "180000"}}
POST /api/businesses/{id}/profile/confirm/
POST /api/businesses/{id}/analysis-runs/ {"goals": ["market", "competitors", "financials", "requirements", "roadmap"]}
     Idempotency-Key: 7f1c…               → 202 with the run id
GET  /api/analysis-runs/{run_id}/        poll until status is completed, partial, needs_input or failed
GET  /api/reports/{report_id}/           report snapshot; /pdf/ for the PDF
```

Run and module statuses: `not_started`, `queued`, `running`, `completed`, `partial`, `failed`,
`needs_input`. Report statuses: `complete`, `partial`, `needs_input`, `failed`.

## Development-only endpoints

Available only when `DJANGO_DEBUG=true` and `GUIDAI_DEMO_MODE=true` (404 otherwise); used by the
browser tests:

* `POST /api/dev/search-failure/` `{"enabled": true}` — simulate a search outage.
* `POST /api/dev/run-scheduler/` `{"now": "2026-12-19T03:30:00+00:00"}` — run one scheduler pass.

## Endpoints

<!-- endpoints:start -->

_103 operations, generated from `docs/openapi.yml`._

### account

| Method | Path | Summary |
|---|---|---|
| POST | `/api/account/delete/` | Permanently delete the account and all business data |
| GET | `/api/account/export/` | Download all account data as JSON |

### agents

| Method | Path | Summary |
|---|---|---|
| GET | `/api/agents/` | The six specialist agents and their contracts |

### analysis-runs

| Method | Path | Summary |
|---|---|---|
| GET | `/api/analysis-runs/{run_id}/` | Run status, module states, partial outputs and errors |
| POST | `/api/analysis-runs/{run_id}/retry/` | Retry selected modules (and their dependants only) |

### assumptions

| Method | Path | Summary |
|---|---|---|
| PATCH | `/api/assumptions/{assumption_id}/` | Edit an assumption |
| DELETE | `/api/assumptions/{assumption_id}/` | Delete an assumption |

### auth

| Method | Path | Summary |
|---|---|---|
| GET | `/api/auth/csrf/` | Set the CSRF cookie and return the token |
| POST | `/api/auth/login/` | Sign in with email and password |
| POST | `/api/auth/logout/` | Sign out |
| GET | `/api/auth/me/` | Current user |
| PATCH | `/api/auth/me/` | Update account name |
| POST | `/api/auth/password/` | Change password |
| POST | `/api/auth/register/` | Create an account and sign in |

### businesses

| Method | Path | Summary |
|---|---|---|
| GET | `/api/businesses/` | List your business workspaces |
| POST | `/api/businesses/` | Create a business workspace (FR-001) |
| GET | `/api/businesses/{business_id}/` | Retrieve a workspace and its profile |
| PATCH | `/api/businesses/{business_id}/` | Update workspace settings or correct profile facts (FR-005) |
| DELETE | `/api/businesses/{business_id}/` | Delete a workspace and all its data |
| GET | `/api/businesses/{business_id}/analysis-runs/` | Analysis execution history |
| POST | `/api/businesses/{business_id}/analysis-runs/` | Start an analysis run (returns 202 with run id) |
| GET | `/api/businesses/{business_id}/assumptions/` | Financial assumptions (editable inputs) |
| POST | `/api/businesses/{business_id}/assumptions/` | Add a financial assumption |
| POST | `/api/businesses/{business_id}/calculate/` | Deterministic what-if calculation (not saved) |
| GET | `/api/businesses/{business_id}/cash-book/` | Opening cash position |
| PUT | `/api/businesses/{business_id}/cash-book/` | Set opening cash |
| GET | `/api/businesses/{business_id}/cash-flow/` | Cash-flow summary: received, paid, net movement and closing cash |
| GET | `/api/businesses/{business_id}/competitors/` | Managed competitor list |
| POST | `/api/businesses/{business_id}/competitors/` | Add a competitor you know (user-provided) |
| GET | `/api/businesses/{business_id}/conversations/` | List conversations for a business |
| GET | `/api/businesses/{business_id}/evidence/` | Evidence records for this business |
| GET | `/api/businesses/{business_id}/executions/` | All agent executions (every attempt) |
| GET | `/api/businesses/{business_id}/financial-records/` | Sales and expense records (FR-016) |
| POST | `/api/businesses/{business_id}/financial-records/` | Record a sale or expense |
| GET | `/api/businesses/{business_id}/forecasts/` | Forecast evaluations (latest first) |
| POST | `/api/businesses/{business_id}/forecasts/` | Evaluate eligibility, backtest against the baseline and show or suppress a forecast |
| GET | `/api/businesses/{business_id}/import-batches/` | Import history |
| GET | `/api/businesses/{business_id}/import-changes/` | Imported transactions whose source values changed (flagged for review) |
| GET | `/api/businesses/{business_id}/integrations/` | Data sources (read-only) |
| POST | `/api/businesses/{business_id}/integrations/` | Add a CSV source or connect the sandbox connector |
| GET | `/api/businesses/{business_id}/market-findings/` | Saved market findings |
| GET | `/api/businesses/{business_id}/metrics/` | User-defined business metrics |
| POST | `/api/businesses/{business_id}/metrics/` | Record a metric value |
| GET | `/api/businesses/{business_id}/notification-preferences/` | Notification preferences for this business |
| PUT | `/api/businesses/{business_id}/notification-preferences/` | Update notification preferences (opt-in) |
| GET | `/api/businesses/{business_id}/onboarding/` | Resume the onboarding conversation (saved draft) |
| GET | `/api/businesses/{business_id}/overview/` | Business overview: summary, latest insights, risks and next actions |
| GET | `/api/businesses/{business_id}/performance/` | Monthly actual versus planned performance |
| POST | `/api/businesses/{business_id}/profile/confirm/` | Confirm the profile as a new immutable version |
| GET | `/api/businesses/{business_id}/profile/versions/` | Profile version history |
| GET | `/api/businesses/{business_id}/profile/versions/{version_id}/` | One profile version |
| GET | `/api/businesses/{business_id}/reminders/` | Reminders for this business |
| POST | `/api/businesses/{business_id}/reminders/` | Create a reminder |
| GET | `/api/businesses/{business_id}/reports/` | Report versions (history is never overwritten) |
| GET | `/api/businesses/{business_id}/reports/latest/` | Latest saved report |
| GET | `/api/businesses/{business_id}/requirements/` | Latest requirements checklist for this business |
| GET | `/api/businesses/{business_id}/roadmap/` | Current approved roadmap with tasks, plus pending proposals |
| POST | `/api/businesses/{business_id}/roadmap/revisions/` | Request a revised plan (FR-017). The proposal must be approved before it changes tasks. |
| GET | `/api/businesses/{business_id}/roadmap/versions/` | All roadmap versions |
| GET | `/api/businesses/{business_id}/tasks/` | List tasks (FR-015) |
| POST | `/api/businesses/{business_id}/tasks/` | Create a task |
| GET | `/api/businesses/{business_id}/trends/` | Historical monthly sales trend with data-sufficiency notes |

### competitors

| Method | Path | Summary |
|---|---|---|
| GET | `/api/competitors/{competitor_id}/` | One competitor |
| PATCH | `/api/competitors/{competitor_id}/` | Edit or restore a competitor |
| DELETE | `/api/competitors/{competitor_id}/` | Remove a competitor from the managed list (old reports keep their snapshot) |

### conversations

| Method | Path | Summary |
|---|---|---|
| POST | `/api/conversations/` | Start a business conversation |
| GET | `/api/conversations/{conversation_id}/` | Conversation with messages |
| PATCH | `/api/conversations/{conversation_id}/` | Archive or rename a conversation |
| POST | `/api/conversations/{conversation_id}/messages/` | Send a message; receive the reply or next question |

### dev

| Method | Path | Summary |
|---|---|---|
| POST | `/api/dev/run-scheduler/` | [Dev only] Run one scheduler pass, optionally at a given time |
| POST | `/api/dev/search-failure/` | [Dev only] Simulate a search outage in demo mode |

### evidence

| Method | Path | Summary |
|---|---|---|
| GET | `/api/evidence/{evidence_id}/` | One evidence record |

### executions

| Method | Path | Summary |
|---|---|---|
| GET | `/api/executions/{execution_id}/` | One agent execution with output |

### financial-records

| Method | Path | Summary |
|---|---|---|
| PATCH | `/api/financial-records/{record_id}/` | Correct a record |
| DELETE | `/api/financial-records/{record_id}/` | Delete a record |

### health

| Method | Path | Summary |
|---|---|---|
| GET | `/api/health/` | Liveness check |

### import-batches

| Method | Path | Summary |
|---|---|---|
| GET | `/api/import-batches/{batch_id}/` | Import preview or result |
| POST | `/api/import-batches/{batch_id}/commit/` | Write the confirmed valid new rows |
| POST | `/api/import-batches/{batch_id}/discard/` | Discard an import preview |

### import-changes

| Method | Path | Summary |
|---|---|---|
| POST | `/api/import-changes/{item_id}/resolve/` | Accept or dismiss a flagged change |

### integrations

| Method | Path | Summary |
|---|---|---|
| GET | `/api/integrations/{connection_id}/` | One data source |
| DELETE | `/api/integrations/{connection_id}/` | Disconnect: clears stored credentials and stops sync. Imported records are kept. |
| POST | `/api/integrations/{connection_id}/csv-preview/` | Upload a CSV and preview valid rows and line errors (nothing is written yet) |
| POST | `/api/integrations/{connection_id}/sync/` | Read transactions from the connector into an import preview (read-only) |

### metrics

| Method | Path | Summary |
|---|---|---|
| DELETE | `/api/metrics/{metric_id}/` | Delete a metric value |

### notifications

| Method | Path | Summary |
|---|---|---|
| GET | `/api/notifications/` | In-app notifications |
| POST | `/api/notifications/{notification_id}/read/` | Mark a notification as read |
| POST | `/api/notifications/read-all/` | Mark all notifications as read |

### profile-schema

| Method | Path | Summary |
|---|---|---|
| GET | `/api/profile-schema/` | Profile field catalogue (types, options and groups) |

### reminders

| Method | Path | Summary |
|---|---|---|
| PATCH | `/api/reminders/{reminder_id}/` | Update, enable or disable a reminder |
| DELETE | `/api/reminders/{reminder_id}/` | Delete a reminder |

### reports

| Method | Path | Summary |
|---|---|---|
| GET | `/api/reports/{report_id}/` | One report version |
| GET | `/api/reports/{report_id}/pdf/` | Download the report as PDF |
| GET | `/api/reports/compare/` | Compare two report versions of the same business |

### requirements-library

| Method | Path | Summary |
|---|---|---|
| GET | `/api/requirements-library/` | Reviewed requirements library with review dates |
| GET | `/api/requirements-library/search/` | Search reviewed passages (RAG retrieval). Returns a coverage gap when nothing matches. |

### roadmap-versions

| Method | Path | Summary |
|---|---|---|
| GET | `/api/roadmap-versions/{version_id}/` | One roadmap version |
| POST | `/api/roadmap-versions/{version_id}/approve/` | Approve or reject a proposed roadmap version |
| POST | `/api/roadmap-versions/{version_id}/reject/` | Approve or reject a proposed roadmap version |

### system

| Method | Path | Summary |
|---|---|---|
| GET | `/api/system/status/` | Provider configuration status (no secrets) and usage today |

### tasks

| Method | Path | Summary |
|---|---|---|
| GET | `/api/tasks/{task_id}/` | One task |
| PATCH | `/api/tasks/{task_id}/` | Update status, due window, notes or dependencies |
| DELETE | `/api/tasks/{task_id}/` | Delete a task you created (roadmap tasks are cancelled instead) |

<!-- endpoints:end -->

Regenerate this table after changing views:

```powershell
$env:DJANGO_DEBUG = "true"
backend\.venv\Scripts\python.exe backend\manage.py spectacular --file docs\openapi.yml
backend\.venv\Scripts\python.exe backend\scripts\generate_docs.py
```
