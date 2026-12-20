#!/usr/bin/env bash
set -euo pipefail

cd /app

echo "[SmartTransit] Ensuring PostGIS extension is enabled..."
python -c "
import os, django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.production')
django.setup()
from django.db import connection
with connection.cursor() as cursor:
    cursor.execute('CREATE EXTENSION IF NOT EXISTS postgis;')
print('[SmartTransit] PostGIS extension verified.')
"

echo "[SmartTransit] Running database migrations..."
python manage.py migrate --noinput

echo "[SmartTransit] Starting Daphne ASGI server on 0.0.0.0:${PORT:-8000}..."
exec daphne -b 0.0.0.0 -p "${PORT:-8000}" --proxy-headers config.asgi:application
