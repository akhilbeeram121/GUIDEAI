# Deployment

GuidAI runs as one container image with four roles: web (gunicorn serving the API and the built
SPA), worker, scheduler, and a one-off migrate step. PostgreSQL is the production database.
The default posture is private: Compose publishes only the web port, and only on `127.0.0.1`.

> The Docker image and Compose file were written but not run on the build machine (no Docker).
> CI includes a Compose smoke test that runs once the repository is pushed.

## Production checklist

1. **Secrets** — set `DJANGO_SECRET_KEY` (50+ random characters), `GUIDAI_ENCRYPTION_KEY` (a Fernet key)
   and the database password through your platform's secret store or `.env` (never commit it).
   ```powershell
   backend\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(50))"
   backend\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```
2. **`DJANGO_DEBUG=false`**, `DJANGO_ALLOWED_HOSTS=<your host>`, `DJANGO_CSRF_TRUSTED_ORIGINS=https://<your host>`.
3. **HTTPS** at a reverse proxy or load balancer that sets `X-Forwarded-Proto`; keep
   `GUIDAI_SECURE_COOKIES=true` and `GUIDAI_SSL_REDIRECT=true` (the defaults when debug is off).
4. **Database** — PostgreSQL 14+ in a private network; `DATABASE_URL=postgres://…`. Back it up before
   each upgrade (`pg_dump`), then run `python manage.py migrate`.
5. **Keep demo mode off** — `GUIDAI_DEMO_MODE=false` (the default). Developer endpoints return 404.
6. **Providers** — set `GUIDAI_ENABLE_PAID_CALLS=true` and the keys you want (ENVIRONMENT_VARIABLES.md);
   review daily quotas and the per-run call budget.
7. **Processes** — run exactly one scheduler; run one or more workers; scale web horizontally.
8. **Checks** — `python manage.py check --deploy` should report only `security.W021` (HSTS preload is
   left to the owner because it is hard to undo).
9. **Smoke test** — `GET /api/health/` returns 200; sign in; run an analysis; download a PDF.

## Docker Compose

```powershell
Copy-Item .env.example .env      # then edit: DJANGO_SECRET_KEY, GUIDAI_ENCRYPTION_KEY, POSTGRES_PASSWORD
docker compose up -d --build
docker compose logs -f web
```

| Service | Role | Network exposure |
|---|---|---|
| `db` | PostgreSQL 16 with a named volume `pgdata` | Compose network only (no published port) |
| `migrate` | `migrate` + `seed_library`, then exits | none |
| `web` | gunicorn on port 8000 inside the container | published as `127.0.0.1:${GUIDAI_HTTP_PORT:-8000}` |
| `worker` | `run_worker` | none |
| `scheduler` | `run_scheduler` | none |

Compose refuses to start if a required secret is missing. It sets `GUIDAI_SECURE_COOKIES=false` and
`GUIDAI_SSL_REDIRECT=false` by default because it serves plain HTTP on loopback; set both to `true`
when a TLS proxy is in front.

### Serving to other machines

Do not change the published address to `0.0.0.0`. Put a TLS-terminating reverse proxy on the host
(Caddy, nginx, or a cloud load balancer) that forwards to `127.0.0.1:8000`, restrict who can reach the
proxy, and set `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS` and the secure cookie settings.
GuidAI has its own account system (email and password); if the deployment is for a restricted
audience such as one organisation, also put the proxy behind that organisation's single sign-on.
Example Caddyfile:

```text
guidai.example.com {
    reverse_proxy 127.0.0.1:8000
}
```

For a temporary look from another machine, use an SSH tunnel instead of widening any bind:
`ssh -L 8000:127.0.0.1:8000 user@server`.

## Without Docker

```bash
cd frontend && npm ci && npm run build                 # produces frontend/dist, served by Django
cd ../backend && pip install -r requirements.txt
export DJANGO_DEBUG=false DJANGO_SECRET_KEY=… DATABASE_URL=… GUIDAI_ENCRYPTION_KEY=…
python manage.py collectstatic --noinput && python manage.py migrate && python manage.py seed_library
gunicorn config.wsgi:application --bind 127.0.0.1:8000 --workers 3    # Linux/macOS
python manage.py run_worker        # separate process (systemd unit, supervisor, …)
python manage.py run_scheduler     # exactly one instance
```

gunicorn does not run on Windows; on a Windows server use `waitress` or run the Linux container.
This was verified locally with production settings: health, SPA routes, static files and API docs
returned 200 and unauthenticated API calls 401, with the security headers set.

## Upgrades and rollback

1. Back up the database.
2. Deploy the new image; run the `migrate` service (or `python manage.py migrate`).
3. Restart web, worker and scheduler.
4. To roll back, redeploy the previous image; restore the backup if a migration changed data.

## Monitoring

* Logs are structured with a request ID on every line (`X-Request-ID`).
* `GET /api/health/` for liveness; the image defines a Docker health check against it.
* Failed jobs stay in `jobs_backgroundjob` with their error; failed modules are visible on each run page.
* Provider usage per user and day is in `agents_providerusage`.
