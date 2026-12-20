# syntax=docker/dockerfile:1
# Built with Root Directory / dockerContext set to: smarttransit
FROM python:3.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DJANGO_SETTINGS_MODULE=config.settings.production \
    PYTHON_DOTENV_DISABLED=1

# GeoDjango / PostGIS system libraries (GDAL, GEOS, PROJ)
RUN apt-get update && apt-get install -y --no-install-recommends \
    binutils \
    gdal-bin \
    libgdal-dev \
    libgeos-dev \
    libproj-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies first for layer caching
COPY requirements.txt /app/requirements.txt
RUN pip install --upgrade pip && pip install -r /app/requirements.txt

# Copy Django project files from smarttransit/
COPY . /app/
RUN chmod +x /app/build.sh /app/scripts/render_entrypoint.sh

# Collect static assets at build time using temporary build-only env values
RUN DJANGO_SECRET_KEY="build-only-placeholder-secret-key-not-used-at-runtime-0123456789" \
    DJANGO_ALLOWED_HOSTS="localhost" \
    POSTGRES_PASSWORD="build-only-placeholder" \
    CHANNEL_LAYER_BACKEND="memory" \
    python manage.py collectstatic --noinput

# Run as non-root user
RUN useradd --create-home --shell /bin/bash appuser \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

ENTRYPOINT ["/app/scripts/render_entrypoint.sh"]
