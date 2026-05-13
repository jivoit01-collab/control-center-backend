from __future__ import annotations

from pathlib import Path

from .env import csv, flag, read_env_file

BASE_DIR = Path(__file__).resolve().parent.parent
ENV = read_env_file(BASE_DIR / ".env")

SECRET_KEY = ENV.get("SECRET_KEY", "unsafe-dev-key")
DEBUG = flag(ENV.get("DEBUG"), default=True)

ALLOWED_HOSTS = csv(ENV.get("ALLOWED_HOSTS")) or ["localhost", "127.0.0.1"]
if DEBUG:
    ALLOWED_HOSTS.extend(["testserver", "*"])

CORS_ALLOWED_ORIGINS = csv(ENV.get("CORS_ALLOWED_ORIGINS"))

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "core",
    "database_connections",
    "employee_hierarchy",
    "inventory",
    "exim_reports",
    "fmcg_sales",
    "realise_dashboard",
]

MIDDLEWARE = [
    "config.middleware.SimpleCorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "core.middleware.RequireApiLoginMiddleware",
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

DATABASES = {
    "default": {
        "ENGINE": ENV.get("DB_ENGINE", "django.db.backends.sqlite3"),
        "NAME": ENV.get("DB_NAME", BASE_DIR / "db.sqlite3"),
        "USER": ENV.get("DB_USER", ""),
        "PASSWORD": ENV.get("DB_PASSWORD", ""),
        "HOST": ENV.get("DB_HOST", ""),
        "PORT": ENV.get("DB_PORT", ""),
    }
}

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

SAP_ENV = ENV

REALISE_DASHBOARD_CONNECTION_KEY = ENV.get(
    "REALISE_DASHBOARD_CONNECTION_KEY",
    ENV.get("INVENTORY_DEFAULT_HANA_CONNECTION_KEY", "jivooilhanadb"),
)
REALISE_DASHBOARD_SCHEMA = ENV.get("REALISE_DASHBOARD_SCHEMA", "JIVO_OIL_HANADB")
REALISE_DASHBOARD_EDIT_PIN = ENV.get("REALISE_DASHBOARD_EDIT_PIN", "")
EMPLOYEE_HIERARCHY_CONNECTION_KEY = ENV.get("EMPLOYEE_HIERARCHY_CONNECTION_KEY", "jsaplive")
EXIM_CONNECTION_KEY = ENV.get("EXIM_CONNECTION_KEY", "exim")
FMCG_SALES_CONNECTION_KEY = ENV.get(
    "FMCG_SALES_CONNECTION_KEY",
    ENV.get("INVENTORY_DEFAULT_HANA_CONNECTION_KEY", REALISE_DASHBOARD_CONNECTION_KEY),
)
FMCG_SALES_SCHEMA = ENV.get("FMCG_SALES_SCHEMA", REALISE_DASHBOARD_SCHEMA)
FMCG_DASHBOARD_CACHE_SECONDS = int(ENV.get("FMCG_DASHBOARD_CACHE_SECONDS", "300") or 300)

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "standard": {
            "format": "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "standard",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": ENV.get("LOG_LEVEL", "INFO"),
    },
}
