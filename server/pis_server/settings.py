"""Configuration lue dans l'environnement. Aucun secret n'a de valeur par défaut hors du mode DEBUG."""

import os

from django.core.exceptions import ImproperlyConfigured

DEBUG = os.environ.get("PIS_DEBUG") == "1"


def secret(name: str) -> str:
    value = os.environ.get(name) or (f"debug-only-{name}" if DEBUG else "")
    if not value:
        raise ImproperlyConfigured(f"{name} doit être défini")
    return value


SECRET_KEY = secret("PIS_SECRET_KEY")
# Clé distincte : changer SECRET_KEY ne doit pas rendre les reçus de commande illisibles.
PIS_RECEIPT_KEY = secret("PIS_RECEIPT_KEY")
PIS_RECEIPT_DAYS = 30

ALLOWED_HOSTS = [h for h in os.environ.get("PIS_ALLOWED_HOSTS", "").split(",") if h]
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = not DEBUG
DATA_UPLOAD_MAX_MEMORY_SIZE = 64 * 1024

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "rest_framework",
    "pis_server.identity",
    "pis_server.access",
    "pis_server.registry",
    "pis_server.documents",
    "pis_server.provenance",
    "pis_server.timeline",
    "pis_server.commitments",
    "pis_server.core",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "pis_server.urls"
WSGI_APPLICATION = "pis_server.wsgi.application"
AUTH_USER_MODEL = "identity.User"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("PIS_DB_NAME", "pis"),
        "USER": os.environ.get("PIS_DB_USER", ""),
        "PASSWORD": os.environ.get("PIS_DB_PASSWORD", ""),
        "HOST": os.environ.get("PIS_DB_HOST", ""),
        "PORT": os.environ.get("PIS_DB_PORT", ""),
        # Une attente de verrou trop longue devient une erreur 503, à réessayer avec la même clé.
        "OPTIONS": {"options": "-c lock_timeout=5000 -c statement_timeout=10000"},
    }
}

USE_TZ = True
TIME_ZONE = "UTC"
LANGUAGE_CODE = "fr"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PARSER_CLASSES": ["pis_server.core.http.StrictJSONParser"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "EXCEPTION_HANDLER": "pis_server.core.http.exception_handler",
}
