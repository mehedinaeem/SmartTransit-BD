# SmartTransit BD

A Django-only intelligent public transport platform for Bangladesh, integrating IoT telemetry and edge computer vision.

## Current scope

This is a new project foundation, written from scratch. It includes environment-specific settings, eleven domain apps, a custom email-based User model, session login/logout, a read-only profile, role permissions, Django Admin, and infrastructure configuration. Vehicle, Seat, Device, Route, Stop, Trip, and VehicleLocation models are implemented with constraints and Admin support; booking, occupancy, reporting, and other workflows remain future work. It includes infrastructure-only health, OpenAPI schema, and Swagger documentation endpoints. It does not implement booking/tracking workflows, transport APIs, WebSocket consumers, hardware firmware, inference, or background tasks.

There is no separate frontend or backend application and no Node.js, npm, or JavaScript build step.

## Technology

- Python and Django 5.2 LTS; Django Templates for server-rendered pages.
- Django REST Framework, django-filter, drf-spectacular, and django-cors-headers.
- GeoDjango with PostgreSQL/PostGIS; psycopg database driver.
- Django Channels with Daphne and a Redis channel layer.
- Celery with Redis as its broker; no tasks or periodic schedules yet.
- Planned browser UI: Bootstrap 5, custom CSS, HTMX, Alpine.js, vanilla JavaScript, Leaflet/OpenStreetMap, and Chart.js. Browser libraries will be pinned and vendored locally when the UI stage begins; no placeholder CDN dependencies are loaded now.
- Hardware target: ESP32, A7670E 4G, and GNSS/GPS.
- Vision target: Raspberry Pi, camera, and a YOLO-based seat occupancy model.

## Structure

```text
smarttransit/
├── manage.py
├── config/
│   ├── settings/{base,development,production}.py
│   ├── urls.py
│   ├── asgi.py
│   ├── wsgi.py
│   └── celery.py
├── apps/
│   ├── accounts/
│   ├── vehicles/
│   ├── routes/
│   ├── trips/
│   ├── bookings/
│   ├── tickets/
│   ├── occupancy/
│   ├── devices/
│   ├── alerts/
│   ├── community/
│   └── dashboard/
├── templates/{base,passenger,operator}/
├── static/{css,js,icons,images}/
├── firmware/
├── vision/
├── docs/ARCHITECTURE.md
├── tests/
├── docker-compose.yml
├── requirements.in
├── requirements.txt
└── .env.example
```

The accounts, vehicles, devices, routes, and trips apps contain models and initial migrations. Other domain apps retain their placeholders. `/accounts/login/`, `/accounts/logout/`, `/app/profile/`, `/admin/`, `/api/health/`, `/api/schema/`, and `/api/docs/` are mounted. The root and business URLs deliberately return 404.

## Local setup

Use Python 3.11 or newer. The resolved dependency set is verified with Python 3.11. GeoDjango needs native GEOS, GDAL, and PostgreSQL client libraries in addition to Python packages. On Debian/Ubuntu, install these system packages through your normal package management process:

```bash
sudo apt install python3-venv libgeos-c1t64 libgdal-dev libpq-dev
```

Package names vary by distribution; some releases name the GEOS package `libgeos-c1v5`. The development Compose file provisions PostgreSQL/PostGIS and Redis; Django continues to run on the host. See [DATABASE.md](docs/DATABASE.md) for prerequisites and service startup. A system check does not start or provision them.

From this directory:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
# Edit .env: set DJANGO_SECRET_KEY and POSTGRES_PASSWORD to separate generated values.
python -c 'import secrets; print(secrets.token_urlsafe(64))'
python manage.py check
# Database-free checks; account and transport persistence tests need PostGIS:
python manage.py test tests.test_foundation tests.test_configuration tests.test_model_validation tests.test_gps_validation
```

Set `DJANGO_SECRET_KEY` in `.env` before running any Django command; a blank or missing secret is rejected. Set `POSTGRES_PASSWORD` before running any Django command or starting Compose; for an existing database it must match its actual password. `DJANGO_DEBUG` is parsed as a boolean, so `False` disables development debug mode. `python-dotenv` loads this directory's `.env` without overriding existing process environment values. Do not commit `.env`.

`requirements.in` holds intentional dependency ranges; `requirements.txt` pins the resolved direct and transitive packages. To update the lock using the optional Python-based `uv` tool, run `uv pip compile requirements.in -o requirements.txt` in the intended Python environment, then review and test the changes.

## Database and Redis

Both development and production use `django.contrib.gis.db.backends.postgis`; there is no SQLite fallback. Configure `POSTGRES_*` values in `.env`. From this directory, start the development services and verify the spatial database through Django:

```bash
docker compose config --quiet
docker compose up -d --wait --wait-timeout 120
python manage.py check
python manage.py check_postgis
```

PostgreSQL/PostGIS is published on loopback port 5432 and Redis on loopback port 6379. Named volumes retain database and Redis data. The PostGIS image enables the extension in the initial database. The development bootstrap account is an administrative role, not a production application role.

See [DATABASE.md](docs/DATABASE.md) for environment setup, health checks, persistence, troubleshooting, and spatial query conventions. No manual Python geographic distance calculations are used.

`AUTH_USER_MODEL` points to `accounts.User`. Initial migrations are committed for accounts, vehicles/seats, devices, routes/stops, and trips; the second vehicles migration adds GPS history. After starting PostgreSQL/PostGIS, apply migrations and create the first administrator:

```bash
python manage.py migrate
python manage.py createsuperuser
python manage.py test tests
```

No default accounts or sample vehicles/routes are seeded. The full test suite requires a reachable database; the system check and foundation/configuration tests do not. See [ACCOUNTS.md](docs/ACCOUNTS.md) for authentication, [MODELS.md](docs/MODELS.md) for the transport schema, and [GPS.md](docs/GPS.md) for GPS timestamp semantics, indexes, latest-position/freshness services, and monotonic device last-seen updates.

`REDIS_URL` is required and is used by both Channels and Celery by default. Optional `CHANNEL_REDIS_URL` and `CELERY_BROKER_URL` overrides can separate them. Redis URLs are validated and have no hardcoded fallback. Logical Redis database numbers are namespaces, not independent reliability or security boundaries; use separate instances when required.

## API infrastructure

- `GET /api/health/` returns exactly `{"django": "ok"}` as JSON, without authentication or database/Redis queries. This is a liveness response, not an infrastructure readiness check.
- `GET /api/schema/` serves the OpenAPI document; add `?format=json` for JSON.
- `GET /api/docs/` serves Swagger UI using locally installed `drf-spectacular-sidecar` assets. No CDN or JavaScript build step is required.

These infrastructure endpoints are intentionally public. Future transport APIs remain authenticated by default. Review documentation access policy when adding those APIs. CORS applies only to `/api/`, with an explicit origin allowlist; session authentication still enforces CSRF on unsafe authenticated requests.

In development, Django serves media under `/media/` only when `DJANGO_DEBUG=True`. In production, serve `STATIC_ROOT` and `MEDIA_ROOT` through properly configured infrastructure; user uploads must not execute as code. `STATICFILES_DIRS` contains authored assets, separate from collected static files.

Validate the API schema with `python manage.py spectacular --validate --fail-on-warn`.

## Runtime entry points

After database provisioning and applying the initial account migration:

```bash
python manage.py runserver
# ASGI alternative:
daphne -b 127.0.0.1 -p 8000 config.asgi:application
# Worker wiring (no application tasks exist yet):
celery -A config worker --loglevel=info
```

HTTP runs through Django. ASGI also includes origin validation and session-auth middleware around an empty WebSocket router. No live streams are exposed yet. Celery result storage is disabled because there are no task-result requirements.

## Production configuration

Set `DJANGO_SETTINGS_MODULE=config.settings.production`, a strong `DJANGO_SECRET_KEY` of at least 50 characters, explicit `DJANGO_ALLOWED_HOSTS`, and a nonempty `POSTGRES_PASSWORD`. Generate a secret with `python -c 'import secrets; print(secrets.token_urlsafe(64))'` and store it outside source control.

Production always disables debug mode, regardless of `DJANGO_DEBUG`, requires HTTPS, enables secure cookies and HSTS, and defaults database TLS to `verify-full`. If using a reverse proxy, configure trusted forwarding headers only after establishing the trust boundary. Configure PostgreSQL certificates and the applicable SSL mode with your infrastructure team. Do not carry local example credentials or the development `POSTGRES_SSLMODE=prefer` setting into production.

Run `python manage.py check --deploy --settings=config.settings.production` with real environment configuration before deployment. Static assets will need `python manage.py collectstatic --noinput` and an appropriate static-file server. This scaffold does not provide a completed production deployment.

## Development phases

1. Foundation and empty apps — this deliverable.
2. PostgreSQL/PostGIS and Redis provisioning and connectivity verification.
3. Account model, domain models, and initial migrations.
4. Passenger and operator template foundations with local browser assets.
5. Telemetry API, Channels, live maps, and spatial nearby queries.
6. Routes, trips, seat state, transaction-safe booking, and tickets.
7. Raspberry Pi occupancy integration and authoritative seat reconciliation.
8. Community reports, permissions, alerts, and measured analytics.
9. Hardware/field integration, operational hardening, and deployment.

See [ARCHITECTURE.md](docs/ARCHITECTURE.md) for boundaries and validation gates. No sample passengers, vehicles, telemetry, or production metrics are created.
