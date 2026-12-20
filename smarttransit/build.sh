#!/usr/bin/env bash
# Render build script (run from Root Directory: smarttransit)
# Never clears or overrides Render system environment variables.
set -o errexit
set -o nounset
set -o pipefail

export DJANGO_SETTINGS_MODULE="${DJANGO_SETTINGS_MODULE:-config.settings.production}"

echo "[SmartTransit] Installing Python dependencies..."
pip install --upgrade pip
pip install -r requirements.txt

echo "[SmartTransit] Validating deployment environment variables..."
python scripts/validate_render_env.py

echo "[SmartTransit] Collecting static files..."
python manage.py collectstatic --no-input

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

echo "[SmartTransit] Checking initial admin bootstrap..."
python manage.py ensure_admin
