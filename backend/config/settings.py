"""Django settings for GuidAI.

All environment-specific values come from environment variables (optionally
loaded from ``backend/.env``). See ENVIRONMENT_VARIABLES.md for the full list.
"""

from __future__ import annotations

import os
import ssl
import sys
import tempfile
import tomllib
from pathlib import Path

from config.env import env_bool, env_float, env_int, env_list, env_str, load_dotenv


def _ensure_windows_ca_bundle() -> None:
    """Include Windows ROOT certificates in SSL_CERT_FILE so httpx trusts local CAs."""
    if sys.platform != "win32" or os.environ.get("SSL_CERT_FILE"):
        return
    try:
        import certifi

        bundle_path = Path(tempfile.gettempdir()) / "guidai_windows_cacert.pem"
        if not bundle_path.exists():
            parts = [Path(certifi.where()).read_text(encoding="utf-8")]
            for cert_bytes, _, _ in ssl.enum_certificates("ROOT"):
                parts.append(ssl.DER_cert_to_PEM_cert(cert_bytes))
            bundle_path.write_text("\n".join(parts), encoding="utf-8")
        os.environ["SSL_CERT_FILE"] = str(bundle_path)
    except Exception:
        pass


_ensure_windows_ca_bundle()

BASE_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BASE_DIR.parent

load_dotenv(BASE_DIR / ".env", REPO_DIR / ".env")

TESTING = "pytest" in sys.modules or env_bool("GUIDAI_TESTING", False)

DEBUG = env_bool("DJANGO_DEBUG", False)

_secret = env_str("DJANGO_SECRET_KEY")
if not _secret:
    if DEBUG or TESTING:
        # Development-only fallback. Production refuses to start without a key.
        _secret = "guidai-insecure-development-key-change-me"
    else:
        raise RuntimeError("DJANGO_SECRET_KEY must be set when DJANGO_DEBUG is false.")
SECRET_KEY = _secret

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", ["localhost", "127.0.0.1", "[::1]", "testserver"])
CSRF_TRUSTED_ORIGINS = env_list(
    "DJANGO_CSRF_TRUSTED_ORIGINS",
    ["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:8000", "http://127.0.0.1:8000"],
)
CORS_ALLOWED_ORIGINS = env_list("GUIDAI_CORS_ALLOWED_ORIGINS", [])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "drf_spectacular",
    "apps.common",
    "apps.accounts",
    "apps.businesses",
    "apps.conversations",
    "apps.jobs",
    "apps.agents",
    "apps.evidence",
    "apps.finance",
    "apps.requirements",
    "apps.tasks",
    "apps.reports",
    "apps.notifications",
    "apps.integrations",
    "apps.analytics",
    "apps.accessibility",
]

MIDDLEWARE = [
    "apps.common.middleware.RequestIDMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "apps.common.middleware.SimpleCorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

_default_sqlite = BASE_DIR / env_str("GUIDAI_SQLITE_PATH", "db.sqlite3")
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": str(_default_sqlite),
        "CONN_MAX_AGE": env_int("DATABASE_CONN_MAX_AGE", 0),
        # WAL + IMMEDIATE transactions let the API server, worker and scheduler
        # share one SQLite file during local development without lock errors.
        "OPTIONS": {
            "timeout": 30,
            "transaction_mode": "IMMEDIATE",
            "init_command": "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;",
        },
    }
}

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

if TESTING:
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

LANGUAGE_CODE = "en"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
FRONTEND_DIST_DIR = Path(env_str("GUIDAI_FRONTEND_DIST", str(REPO_DIR / "frontend" / "dist")))
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"
        if not (DEBUG or TESTING)
        else "django.contrib.staticfiles.storage.StaticFilesStorage"
    },
}
WHITENOISE_ROOT = FRONTEND_DIST_DIR if FRONTEND_DIST_DIR.is_dir() else None

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Sessions, cookies and transport security -------------------------------------------
SESSION_COOKIE_HTTPONLY = env_bool("DJANGO_SESSION_COOKIE_HTTPONLY", True)
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = env_int("GUIDAI_SESSION_AGE_SECONDS", 60 * 60 * 24 * 14)
CSRF_COOKIE_HTTPONLY = False  # The SPA reads the token and echoes it in X-CSRFToken.
CSRF_COOKIE_SAMESITE = "Lax"
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "same-origin"
if not DEBUG and not TESTING:
    SESSION_COOKIE_SECURE = env_bool("DJANGO_SESSION_COOKIE_SECURE", env_bool("GUIDAI_SECURE_COOKIES", True))
    CSRF_COOKIE_SECURE = env_bool("DJANGO_CSRF_COOKIE_SECURE", env_bool("GUIDAI_SECURE_COOKIES", True))
    SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT", env_bool("GUIDAI_SSL_REDIRECT", True))
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = env_int("DJANGO_SECURE_HSTS_SECONDS", env_int("GUIDAI_HSTS_SECONDS", 31536000))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
else:
    SESSION_COOKIE_SECURE = env_bool("DJANGO_SESSION_COOKIE_SECURE", False)
    CSRF_COOKIE_SECURE = env_bool("DJANGO_CSRF_COOKIE_SECURE", False)
    SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT", False)
    SECURE_HSTS_SECONDS = env_int("DJANGO_SECURE_HSTS_SECONDS", 0)

CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", [])

# --- Django REST Framework ----------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["apps.common.auth.SessionAuthentication401"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["apps.common.envelope.EnvelopeJSONRenderer"],
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
        "rest_framework.parsers.MultiPartParser",
        "rest_framework.parsers.FormParser",
    ],
    "EXCEPTION_HANDLER": "apps.common.exceptions.envelope_exception_handler",
    "DEFAULT_SCHEMA_CLASS": "apps.common.openapi.GuidAIAutoSchema",
    "DEFAULT_THROTTLE_CLASSES": [],
    "DEFAULT_THROTTLE_RATES": {
        "auth": env_str("GUIDAI_THROTTLE_AUTH", "30/min"),
        "auth_login": env_str("THROTTLE_AUTH_LOGIN", "10/min"),
        "auth_register": env_str("THROTTLE_AUTH_REGISTER", "5/min"),
        "analysis": env_str("THROTTLE_ANALYSIS", env_str("GUIDAI_THROTTLE_ANALYSIS", "30/min")),
        "search": env_str("THROTTLE_SEARCH", "30/min"),
        "financial": env_str("THROTTLE_FINANCIAL", "60/min"),
        "reports": env_str("THROTTLE_REPORTS", "30/min"),
        "exports": env_str("THROTTLE_EXPORTS", env_str("GUIDAI_THROTTLE_EXPORT", "10/min")),
        "mentor": env_str("THROTTLE_MENTOR", "60/min"),
        "admin": env_str("THROTTLE_ADMIN", "60/min"),
        "admin_dashboard": env_str("THROTTLE_ADMIN_DASHBOARD", "60/min"),
        "admin_users": env_str("THROTTLE_ADMIN_USERS", "60/min"),
        "admin_mentors": env_str("THROTTLE_ADMIN_MENTORS", "30/min"),
        "admin_invitations": env_str("THROTTLE_ADMIN_INVITATIONS", "10/min"),
        "admin_audit": env_str("THROTTLE_ADMIN_AUDIT", "30/min"),
        "invitation_accept": env_str("THROTTLE_INVITATION_ACCEPT", "10/min"),
        "audit": env_str("THROTTLE_AUDIT", "30/min"),
        "chat": env_str("GUIDAI_THROTTLE_CHAT", "120/hour"),
        "import": env_str("GUIDAI_THROTTLE_IMPORT", "60/hour"),
        "export": env_str("GUIDAI_THROTTLE_EXPORT", "20/hour"),
        "voice_stt": env_str("GUIDAI_THROTTLE_VOICE_STT", "60/hour"),
        "voice_tts": env_str("GUIDAI_THROTTLE_VOICE_TTS", "120/hour"),
        "voice_translate": env_str("GUIDAI_THROTTLE_VOICE_TRANSLATE", "120/hour"),
    },
    "TEST_REQUEST_DEFAULT_FORMAT": "json",
    "UNAUTHENTICATED_USER": "django.contrib.auth.models.AnonymousUser",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "GuidAI API",
    "DESCRIPTION": (
        "GuidAI business intelligence and execution API. Every JSON response is wrapped in an "
        "envelope: {request_id, status, data, warnings, errors}. Authentication uses Django "
        "session cookies; unsafe methods require the X-CSRFToken header."
    ),
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "ENUM_NAME_OVERRIDES": {
        "ExecutionStatusEnum": "apps.agents.models.ExecutionStatus",
        "TaskStatusEnum": "apps.tasks.models.BusinessTask.Status",
        "RoadmapStatusEnum": "apps.tasks.models.RoadmapVersion.Status",
        "RecordKindEnum": "apps.finance.models.FinancialRecord.Kind",
    },
    "POSTPROCESSING_HOOKS": [
        "drf_spectacular.hooks.postprocess_schema_enums",
        "apps.common.openapi.wrap_responses_in_envelope",
    ],
}

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "guidai-default",
    }
}

# --- GuidAI-specific configuration -------------------------------------------------------
_defaults_path = Path(env_str("GUIDAI_DEFAULTS_FILE", str(BASE_DIR / "config" / "guidai_defaults.toml")))
with _defaults_path.open("rb") as fh:
    _TOML = tomllib.load(fh)

DEMO_MODE = env_bool("GUIDAI_DEMO_MODE", False)

GUIDAI = {
    "DEMO_MODE": DEMO_MODE,
    "ENABLE_PAID_CALLS": env_bool("GUIDAI_ENABLE_PAID_CALLS", False),
    "DEV_TOOLS": (DEBUG or TESTING) and (DEMO_MODE or TESTING),
    "LLM": {
        "PROVIDER": env_str("GUIDAI_LLM_PROVIDER", "none").lower(),
        "BASE_URL": env_str("GUIDAI_LLM_BASE_URL", "https://api.openai.com/v1"),
        "API_KEY": env_str("GUIDAI_LLM_API_KEY"),
        "MODEL": env_str("GUIDAI_LLM_MODEL", ""),
        "RESPONSE_FORMAT": env_str("GUIDAI_LLM_RESPONSE_FORMAT", "json_object").lower(),
        "TEMPERATURE": env_float("GUIDAI_LLM_TEMPERATURE", 0.2),
        "MAX_TOKENS": env_int("GUIDAI_LLM_MAX_TOKENS", _TOML["usage"]["llm_max_output_tokens"]),
        "FALLBACK_PROVIDER": env_str("GUIDAI_LLM_FALLBACK_PROVIDER", "none").lower(),
        "FALLBACK_BASE_URL": env_str("GUIDAI_LLM_FALLBACK_BASE_URL"),
        "FALLBACK_API_KEY": env_str("GUIDAI_LLM_FALLBACK_API_KEY"),
        "FALLBACK_MODEL": env_str("GUIDAI_LLM_FALLBACK_MODEL"),
    },
    "SEARCH": {
        "PROVIDER": env_str("GUIDAI_SEARCH_PROVIDER", "none").lower(),
        "TAVILY_API_KEY": env_str("GUIDAI_TAVILY_API_KEY"),
        "TAVILY_ENDPOINT": env_str("GUIDAI_TAVILY_ENDPOINT", "https://api.tavily.com/search"),
        "COUNTRY": env_str("GUIDAI_SEARCH_COUNTRY", "IN"),
        "RESULTS_PER_QUERY": env_int("GUIDAI_SEARCH_RESULTS_PER_QUERY", 8),
        "MAX_QUERIES_PER_MODULE": env_int("GUIDAI_SEARCH_MAX_QUERIES_PER_MODULE", 3),
    },
    "FETCH": {
        "ALLOWED_DOMAINS": env_list(
            "GUIDAI_FETCH_ALLOWED_DOMAINS",
            ["gov.in", "nic.in", "fssai.gov.in", "gst.gov.in", "udyamregistration.gov.in", "ap.gov.in", "sansad.in"],
        ),
        "MAX_BYTES": env_int("GUIDAI_FETCH_MAX_BYTES", 1_500_000),
        "MAX_REDIRECTS": env_int("GUIDAI_FETCH_MAX_REDIRECTS", 3),
    },
    "RUN": {
        "EXTERNAL_CALL_TIMEOUT_SECONDS": env_float(
            "GUIDAI_EXTERNAL_CALL_TIMEOUT_SECONDS", _TOML["run"]["external_call_timeout_seconds"]
        ),
        "TRANSIENT_RETRIES": env_int("GUIDAI_TRANSIENT_RETRIES", _TOML["run"]["transient_retries"]),
        "MAX_EXTERNAL_CALLS_PER_RUN": env_int(
            "GUIDAI_MAX_EXTERNAL_CALLS_PER_RUN", _TOML["run"]["max_external_calls_per_run"]
        ),
        "PARALLEL_MODULES": env_bool("GUIDAI_PARALLEL_MODULES", _TOML["run"]["parallel_modules"]),
    },
    "USAGE": {
        "DAILY_LLM_CALLS_PER_USER": env_int("GUIDAI_DAILY_LLM_CALLS_PER_USER", _TOML["usage"]["daily_llm_calls_per_user"]),
        "DAILY_SEARCH_CALLS_PER_USER": env_int(
            "GUIDAI_DAILY_SEARCH_CALLS_PER_USER", _TOML["usage"]["daily_search_calls_per_user"]
        ),
    },
    "FORECAST": {
        "MIN_CONSECUTIVE_MONTHS": env_int("GUIDAI_FORECAST_MIN_MONTHS", _TOML["forecast"]["min_consecutive_months"]),
        "WINDOW": env_int("GUIDAI_FORECAST_WINDOW", _TOML["forecast"]["moving_average_window"]),
        "BACKTEST_MONTHS": env_int("GUIDAI_FORECAST_BACKTEST_MONTHS", _TOML["forecast"]["backtest_months"]),
    },
    "REQUIREMENTS": {
        "STALE_AFTER_DAYS": env_int("GUIDAI_REQUIREMENTS_STALE_DAYS", _TOML["requirements"]["stale_after_days"]),
    },
    "FINANCE": _TOML["finance"],
    "DEFAULTS": _TOML["defaults"],
    "JOBS": {
        "EAGER": env_bool("GUIDAI_JOBS_EAGER", False),
        "POLL_SECONDS": env_float("GUIDAI_WORKER_POLL_SECONDS", 1.0),
        "STALE_LOCK_SECONDS": env_int("GUIDAI_WORKER_STALE_LOCK_SECONDS", 900),
    },
    "SCHEDULER": {"INTERVAL_SECONDS": env_int("GUIDAI_SCHEDULER_INTERVAL_SECONDS", 60)},
    "ENCRYPTION_KEY": env_str("GUIDAI_ENCRYPTION_KEY"),
    "ENABLE_SANDBOX_CONNECTOR": env_bool("GUIDAI_ENABLE_SANDBOX_CONNECTOR", DEBUG or TESTING),
    "ACCESSIBILITY": {
        "VOICE_ENABLED": env_bool("GUIDAI_VOICE_ENABLED", True),
        "VOICE_PROVIDER": env_str("GUIDAI_VOICE_PROVIDER", "elevenlabs").lower(),
        "STT_PROVIDER": env_str("GUIDAI_STT_PROVIDER", env_str("GUIDAI_VOICE_PROVIDER", "elevenlabs")).lower(),
        "STT_FALLBACK_PROVIDER": env_str("GUIDAI_STT_FALLBACK_PROVIDER", "").lower(),
        "TTS_PROVIDER": env_str("GUIDAI_TTS_PROVIDER", env_str("GUIDAI_VOICE_PROVIDER", "elevenlabs")).lower(),
        "VOICESTUDIO_BASE_URL": env_str("GUIDAI_VOICESTUDIO_BASE_URL", "http://127.0.0.1:3900/v1"),
        "VOICESTUDIO_API_KEY": env_str("GUIDAI_VOICESTUDIO_API_KEY", "local"),
        "VOICESTUDIO_TTS_MODEL": env_str("GUIDAI_VOICESTUDIO_TTS_MODEL", "tts-1"),
        "VOICESTUDIO_STT_MODEL": env_str("GUIDAI_VOICESTUDIO_STT_MODEL", "whisper-1"),
        "VOICESTUDIO_TIMEOUT": env_float("GUIDAI_VOICESTUDIO_TIMEOUT", 120.0),
        "ELEVENLABS_API_KEY": env_str("GUIDAI_ELEVENLABS_API_KEY", ""),
        "ELEVENLABS_BASE_URL": env_str("GUIDAI_ELEVENLABS_BASE_URL", "https://api.elevenlabs.io/v1"),
        "ELEVENLABS_MODEL_ID": env_str("GUIDAI_ELEVENLABS_MODEL_ID", "eleven_v4_turbo"),
        "ELEVENLABS_STT_MODEL": env_str("GUIDAI_ELEVENLABS_STT_MODEL", "scribe_v2"),
        "ELEVENLABS_VOICE_ID": env_str("GUIDAI_ELEVENLABS_VOICE_ID", "hpp4J3VqNfWAUOO0d1Us"),
        "ELEVENLABS_TIMEOUT": env_float("GUIDAI_ELEVENLABS_TIMEOUT", 45.0),
        "TRANSLATION_PROVIDER": env_str("GUIDAI_TRANSLATION_PROVIDER", "indictrans2").lower(),
        "INDICTRANS_URL": env_str("GUIDAI_INDICTRANS_URL", ""),
        "TRANSLATION_TIMEOUT": env_float("GUIDAI_TRANSLATION_TIMEOUT", 120.0),
        "TRANSLATION_DEVICE": env_str("GUIDAI_TRANSLATION_DEVICE", "cpu").lower(),
        "DEFAULT_LANGUAGE": env_str("GUIDAI_DEFAULT_LANGUAGE", "en-IN"),
        "SUPPORTED_LANGUAGES": env_list("GUIDAI_SUPPORTED_LANGUAGES", ["en-IN", "te-IN", "hi-IN"]),
        "AUDIO_MAX_SIZE_MB": env_int("GUIDAI_AUDIO_MAX_SIZE_MB", 20),
        "AUDIO_MAX_DURATION_SECONDS": env_int("GUIDAI_AUDIO_MAX_DURATION_SECONDS", 120),
    },
}

PLAN_ACTUAL_WARNING_THRESHOLD_PCT = env_int("PLAN_ACTUAL_WARNING_THRESHOLD_PCT", 15)

LOG_LEVEL = env_str("GUIDAI_LOG_LEVEL", "INFO")
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"request_id": {"()": "apps.common.middleware.RequestIDLogFilter"}},
    "formatters": {
        "standard": {"format": "%(asctime)s %(levelname)s [%(request_id)s] %(name)s: %(message)s"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "standard", "filters": ["request_id"]},
    },
    "root": {"handlers": ["console"], "level": LOG_LEVEL},
    "loggers": {
        "django.db.backends": {"level": "WARNING"},
        "httpx": {"level": "WARNING"},
        "httpcore": {"level": "WARNING"},
    },
}
