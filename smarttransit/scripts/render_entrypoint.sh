#!/usr/bin/env bash
# Render Docker runtime entrypoint (never clears or overrides Render env vars).
set -euo pipefail

cd /app
export DJANGO_SETTINGS_MODULE="${DJANGO_SETTINGS_MODULE:-config.settings.production}"

echo "[SmartTransit] Validating deployment environment variables..."
python scripts/validate_render_env.py

echo "[SmartTransit] Ensuring PostGIS extension is enabled..."
python -c "
import django
django.setup()
from django.db import connection
with connection.cursor() as cursor:
    cursor.execute('CREATE EXTENSION IF NOT EXISTS postgis;')
print('[SmartTransit] PostGIS extension verified.')
"

echo "[SmartTransit] Running database migrations..."
python manage.py migrate --noinput

echo "[SmartTransit] Checking initial admin bootstrap..."
python manage.py ensure_admin

echo "[SmartTransit] Starting Daphne ASGI server on 0.0.0.0:${PORT:-8000}..."
exec daphne -b 0.0.0.0 -p "${PORT:-8000}" --proxy-headers config.asgi:application
