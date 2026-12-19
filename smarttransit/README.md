# SmartTransit BD

A Django-only intelligent public transport platform for Bangladesh, integrating IoT telemetry and edge computer vision.

## Current scope

This is a new project foundation, written from scratch. It includes environment-specific settings, eleven empty Django apps, template/static placeholders, Django Admin, and infrastructure configuration. It does not implement passenger or operator features, APIs, WebSocket consumers, database models, hardware firmware, inference, or background tasks.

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
├── requirements.in
├── requirements.txt
└── .env.example
```

Each app contains an AppConfig, empty migrations package, and model/view/admin/test/URL placeholders. Only `/admin/` is mounted. The root and business URLs deliberately return 404.

## Local setup

Use Python 3.11 or newer. The resolved dependency set is verified with Python 3.11. GeoDjango needs native GEOS, GDAL, and PostgreSQL client libraries in addition to Python packages. On Debian/Ubuntu, install these system packages through your normal package management process:

```bash
sudo apt install python3-venv libgeos-c1t64 libgdal-dev libpq-dev
```

Package names vary by distribution; some releases name the GEOS package `libgeos-c1v5`. PostgreSQL with the PostGIS extension and Redis must be provisioned separately for database and queue operations. A system check does not start or provision them.

From this directory:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
python manage.py check
python manage.py test tests
```

Edit `.env` with local database credentials before using database-backed commands. `python-dotenv` loads this directory's `.env` without overriding existing process environment values. Do not commit `.env`.

`requirements.in` holds intentional dependency ranges; `requirements.txt` pins the resolved direct and transitive packages. To update the lock using the optional Python-based `uv` tool, run `uv pip compile requirements.in -o requirements.txt` in the intended Python environment, then review and test the changes.

## Database and Redis

Both development and production use `django.contrib.gis.db.backends.postgis`; there is no SQLite fallback. Configure `POSTGRES_*` values in `.env`. Provision a database owned by the application role, and have an authorized database administrator enable `CREATE EXTENSION IF NOT EXISTS postgis;` in that database.

No application migrations are generated or applied in this stage. Define the custom user model and set `AUTH_USER_MODEL` in the accounts/model stage **before the first database migration**. The current built-in user configuration is only Django's foundation default, not a finalized account design.

Once the database and initial model design are ready, the later setup stage will run migrations, create an admin user, and start the server. Starting `runserver` now requires a reachable database for migration checks; the system check and foundation tests do not.

Redis URLs use database 0 for Channels and database 1 for Celery. These are logical namespaces, not independent reliability or security boundaries. Configure separate instances if production policies require isolation.

## Runtime entry points

After database provisioning and the initial model/migration stage:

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

Production disables debug mode, requires HTTPS, enables secure cookies and HSTS, and defaults database TLS to `verify-full`. If using a reverse proxy, configure trusted forwarding headers only after establishing the trust boundary. Configure PostgreSQL certificates and the applicable SSL mode with your infrastructure team. Do not carry local example credentials or the development `POSTGRES_SSLMODE=prefer` setting into production.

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
