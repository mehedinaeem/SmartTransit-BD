#!/usr/bin/env bash
# Render build script (run from Root Directory: smarttransit)
set -o errexit
set -o nounset
set -o pipefail

export DJANGO_SETTINGS_MODULE="${DJANGO_SETTINGS_MODULE:-config.settings.production}"

echo "[SmartTransit] Installing Python dependencies..."
pip install --upgrade pip
pip install -r requirements.txt

echo "[SmartTransit] Collecting static files..."
python manage.py collectstatic --no-input

if [ -n "${DATABASE_URL:-}" ] || [ -n "${POSTGRES_PASSWORD:-}" ]; then
  echo "[SmartTransit] Ensuring PostGIS extension is enabled..."
  python -c "
import django
django.setup()
from django.db import connection
with connection.cursor() as cursor:
    cursor.execute('CREATE EXTENSION IF NOT EXISTS postgis;')
print('[SmartTransit] PostGIS extension verified.')
"
  echo "[SmartTransit] Applying database migrations..."
  python manage.py migrate --no-input
else
  echo "[SmartTransit] Skipping migrations during build (DATABASE_URL not set)."
fi
