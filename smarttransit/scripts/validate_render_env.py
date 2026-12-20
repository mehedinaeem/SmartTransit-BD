#!/usr/bin/env python
"""Safe pre-flight environment validation for Render / production deployments.

Reports missing or malformed environment variable NAMES only.
NEVER prints secret values, passwords, connection strings, or tokens.
"""
import os
import sys
from urllib.parse import urlsplit


def _present(name):
    return bool(os.environ.get(name, "").strip())


def validate():
    errors = []
    warnings = []

    settings_module = os.environ.get("DJANGO_SETTINGS_MODULE", "").strip()
    render_env = bool(os.environ.get("RENDER", "").strip())

    # 1. DJANGO_SECRET_KEY
    secret_key = os.environ.get("DJANGO_SECRET_KEY", "").strip()
    if not secret_key:
        msg = "DJANGO_SECRET_KEY is missing or empty."
        if _present("SECRET_KEY"):
            msg += " (Found 'SECRET_KEY' in environment — rename it to 'DJANGO_SECRET_KEY'.)"
        errors.append(msg)
    elif len(secret_key) < 32 or len(set(secret_key)) < 5 or secret_key.startswith("django-insecure-"):
        errors.append(
            "DJANGO_SECRET_KEY does not meet production strength requirements "
            "(must be at least 32 characters, at least 5 unique characters, and not start with 'django-insecure-')."
        )

    # 2. Database: DATABASE_URL or POSTGRES_PASSWORD
    database_url = os.environ.get("DATABASE_URL", "").strip()
    if database_url:
        try:
            parsed = urlsplit(database_url)
            valid_db = (
                parsed.scheme in {"postgres", "postgresql", "postgis"}
                and bool(parsed.hostname)
                and bool(parsed.path.lstrip("/"))
                and bool(parsed.password)
            )
            _ = parsed.port
        except ValueError:
            valid_db = False
        if not valid_db:
            errors.append(
                "DATABASE_URL is malformed or missing credentials/database name "
                "(expected postgres://USER:PASSWORD@HOST:PORT/DBNAME)."
            )
    elif not _present("POSTGRES_PASSWORD"):
        errors.append(
            "DATABASE_URL is missing (and fallback POSTGRES_PASSWORD is also unset). "
            "Attach a PostgreSQL database and set DATABASE_URL."
        )

    # 3. Allowed hosts
    raw_hosts = os.environ.get("DJANGO_ALLOWED_HOSTS", "")
    hosts = [h.strip() for h in raw_hosts.split(",") if h.strip()]
    render_host = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "").strip()
    if render_host and render_host not in hosts:
        hosts.append(render_host)
    if not hosts:
        errors.append(
            "DJANGO_ALLOWED_HOSTS is missing (and RENDER_EXTERNAL_HOSTNAME is not set)."
        )
    elif "*" in hosts:
        errors.append("DJANGO_ALLOWED_HOSTS must not contain wildcard '*' in production.")

    # 4. Redis / Channels
    channel_backend = os.environ.get("CHANNEL_LAYER_BACKEND", "redis").strip().lower()
    redis_url = os.environ.get("REDIS_URL", "").strip()
    if redis_url:
        try:
            parsed = urlsplit(redis_url)
            valid_redis = parsed.scheme in {"redis", "rediss"} and bool(parsed.hostname)
            _ = parsed.port
        except ValueError:
            valid_redis = False
        if not valid_redis:
            errors.append("REDIS_URL is malformed (expected redis:// or rediss:// URL).")
    elif channel_backend != "memory" and not render_env:
        errors.append(
            "REDIS_URL is missing (set REDIS_URL or set CHANNEL_LAYER_BACKEND=memory)."
        )
    elif render_env and channel_backend != "memory":
        warnings.append(
            "REDIS_URL is not set; Channels will use InMemoryChannelLayer on this single Render instance."
        )

    # Summary output (variable names and presence only — never values)
    checked = [
        ("DJANGO_SETTINGS_MODULE", settings_module or "(auto: production on Render)"),
        ("DJANGO_SECRET_KEY", "SET" if _present("DJANGO_SECRET_KEY") else "MISSING"),
        ("DATABASE_URL", "SET" if _present("DATABASE_URL") else ("FALLBACK: POSTGRES_PASSWORD" if _present("POSTGRES_PASSWORD") else "MISSING")),
        ("DJANGO_ALLOWED_HOSTS / RENDER_EXTERNAL_HOSTNAME", "SET" if hosts else "MISSING"),
        ("REDIS_URL", "SET" if _present("REDIS_URL") else "UNSET (in-memory fallback on Render)"),
    ]
    print("[SmartTransit] Environment check:")
    for key, status in checked:
        print(f"  - {key}: {status}")

    for warn in warnings:
        print(f"[SmartTransit] WARNING: {warn}", file=sys.stderr)

    if errors:
        print("[SmartTransit] ERROR: Missing or invalid deployment environment variables:", file=sys.stderr)
        for err in errors:
            print(f"  * {err}", file=sys.stderr)
        print(
            "[SmartTransit] Action: Add the missing variables in Render Dashboard -> Service -> Environment, then redeploy.",
            file=sys.stderr,
        )
        return 1

    print("[SmartTransit] Environment validation passed.")
    return 0


if __name__ == "__main__":
    sys.exit(validate())
