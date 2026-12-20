# GuidAI production image: Django API + background worker/scheduler + the built React app.
# Used by docker-compose.yml. Build: docker build -t guidai:local .

# --- Stage 1: build the frontend ----------------------------------------------------------
FROM node:22-bookworm-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# --- Stage 2: Python application ----------------------------------------------------------
FROM python:3.13-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    GUIDAI_FRONTEND_DIST=/app/frontend/dist
WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install -r requirements.txt
COPY backend/ ./
COPY --from=frontend /app/frontend/dist /app/frontend/dist
# Static files for the admin and API docs; DEBUG only affects this build step.
RUN DJANGO_DEBUG=true python manage.py collectstatic --noinput -v 0 \
    && useradd --create-home --uid 10001 guidai \
    && mkdir -p /data \
    && chown guidai:guidai /data
USER guidai
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health/', timeout=4)"
# Binds inside the container only; docker-compose.yml publishes it on 127.0.0.1.
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--timeout", "120", "--access-logfile", "-"]
