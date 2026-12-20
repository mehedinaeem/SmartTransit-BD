"""Typed environment access. Error messages never include secret values."""
import os
from urllib.parse import parse_qs, unquote, urlsplit

from django.core.exceptions import ImproperlyConfigured


def env_required(name):
    value = os.getenv(name, "")
    if not value.strip():
        raise ImproperlyConfigured(f"Set {name} in the environment or project .env file.")
    return value


def env_bool(name, default=False):
    value = os.getenv(name)
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in {"true", "1", "yes", "on"}:
        return True
    if normalized in {"false", "0", "no", "off"}:
        return False
    raise ImproperlyConfigured(f"{name} must be a boolean (True or False).")


def env_list(name, default=""):
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


def env_int(name, default, *, minimum=0):
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError:
        raise ImproperlyConfigured(f"{name} must be an integer.") from None
    if value < minimum:
        raise ImproperlyConfigured(f"{name} must be at least {minimum}.")
    return value


def env_redis_url(name, default=None):
    value = os.getenv(name, default)
    if not value:
        raise ImproperlyConfigured(f"Set {name} in the environment or project .env file.")
    try:
        parsed = urlsplit(value)
        valid = parsed.scheme in {"redis", "rediss"} and parsed.hostname
        parsed.port  # Validate a port when one is supplied.
    except ValueError:
        valid = False
    if not valid:
        raise ImproperlyConfigured(f"{name} must be a valid redis:// or rediss:// URL.")
    return value


def env_database_config():
    """Build PostGIS DATABASES['default'] from DATABASE_URL or POSTGRES_* vars."""
    database_url = os.getenv("DATABASE_URL", "").strip()
    if database_url:
        try:
            parsed = urlsplit(database_url)
            valid = parsed.scheme in {"postgres", "postgresql", "postgis"} and parsed.hostname
            port = parsed.port or 5432
        except ValueError:
            valid = False
            port = 5432
        name = parsed.path.lstrip("/") if valid else ""
        if not valid or not name:
            raise ImproperlyConfigured("DATABASE_URL must be a valid postgres:// or postgresql:// URL.")
        query = parse_qs(parsed.query)
        sslmode = (query.get("sslmode") or [os.getenv("POSTGRES_SSLMODE", "prefer")])[0]
        return {
            "ENGINE": "django.contrib.gis.db.backends.postgis",
            "NAME": unquote(name),
            "USER": unquote(parsed.username or ""),
            "PASSWORD": unquote(parsed.password or ""),
            "HOST": parsed.hostname,
            "PORT": str(port),
            "CONN_MAX_AGE": env_int("DATABASE_CONN_MAX_AGE", 60, minimum=0),
            "CONN_HEALTH_CHECKS": True,
            "OPTIONS": {
                "sslmode": sslmode,
                "connect_timeout": 5,
                "application_name": "smarttransit",
            },
        }

    return {
        "ENGINE": "django.contrib.gis.db.backends.postgis",
        "NAME": os.getenv("POSTGRES_DB", "smarttransit"),
        "USER": os.getenv("POSTGRES_USER", "smarttransit"),
        "PASSWORD": env_required("POSTGRES_PASSWORD"),
        "HOST": os.getenv("POSTGRES_HOST", "localhost"),
        "PORT": os.getenv("POSTGRES_PORT", "5432"),
        "CONN_MAX_AGE": env_int("DATABASE_CONN_MAX_AGE", 0, minimum=0),
        "OPTIONS": {
            "sslmode": os.getenv("POSTGRES_SSLMODE", "prefer"),
            "connect_timeout": 5,
            "application_name": "smarttransit",
        },
    }
