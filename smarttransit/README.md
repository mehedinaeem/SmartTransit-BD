# SmartTransit BD

A Django-only intelligent public transport platform for Bangladesh, integrating IoT telemetry and edge computer vision.

## Current scope

This is a new project foundation, written from scratch. It includes environment-specific settings, eleven domain apps, a custom email-based User model, session login/logout, a read-only profile, role permissions, Django Admin, and infrastructure configuration. Vehicle, Seat, Device, Route, Stop, Trip, and VehicleLocation models are implemented with constraints and Admin support; booking, occupancy, reporting, and other workflows remain future work. It includes infrastructure-only health, OpenAPI schema, and Swagger documentation endpoints. The session-protected passenger home at `/app/` uses browser permission and the [PostGIS nearby API](docs/NEARBY_VEHICLES.md) to find real buses, with quick actions and five-item mobile navigation. The real hardware GPS ingestion endpoint is implemented at `POST /api/v1/vehicles/location/`. Session-authenticated vehicle broadcasts are available at `/ws/vehicles/`. The passenger [live tracking page](docs/LIVE_TRACKING.md) at `/app/live/` displays real GPS, route stops, and destination with smooth WebSocket marker updates. Booking workflows, hardware firmware, inference, and background tasks remain future work.

There is no separate frontend or backend application and no Node.js, npm, or JavaScript build step.

## Technology

- Python and Django 5.2 LTS; Django Templates for server-rendered pages.
- Django REST Framework, django-filter, drf-spectacular, and django-cors-headers.
- GeoDjango with PostgreSQL/PostGIS; psycopg database driver.
- Django Channels with Daphne and a Redis channel layer.
- Celery with Redis as its broker; no tasks or periodic schedules yet.
- Browser UI foundation: Django Templates, locally vendored Bootstrap 5, HTMX and Alpine.js, with custom CSS and vanilla JavaScript. Passenger/operator layouts and reusable feedback/navigation partials are available. Leaflet/OpenStreetMap and Chart.js remain planned for their feature stages.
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

The accounts, vehicles, devices, routes, and trips apps contain models and initial migrations. Other domain apps retain their placeholders. `/accounts/login/`, `/accounts/logout/`, `/app/`, `/app/profile/`, `/admin/`, `/api/health/`, `/api/schema/`, `/api/docs/`, and `/api/v1/vehicles/location/` are mounted. The root and other unimplemented transport URLs deliberately return 404.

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
python manage.py test tests.test_passenger_home tests.test_ui_foundation tests.test_foundation tests.test_configuration tests.test_model_validation tests.test_gps_validation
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

`AUTH_USER_MODEL` points to `accounts.User`. Initial migrations are committed for accounts, vehicles/seats, devices, routes/stops, and trips; the second vehicles migration adds GPS history. Later migrations add public device-key selectors and source-device GPS deduplication. After starting PostgreSQL/PostGIS, apply migrations and create the first administrator:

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

## Hardware GPS ingestion

`POST /api/v1/vehicles/location/` uses `X-Device-Key: <public-device-key-UUID>.<secret>`, independent of browser sessions. Register an active GPS_TRACKER Device and Vehicle in Admin, then run `python manage.py rotate_device_key DEVICE_IDENTIFIER` to provision a credential explicitly. The raw secret is printed once and is never seeded or stored in plaintext.

The endpoint validates coordinates, measurements, capture time/fix, current vehicle assignment, stale/new data, and retries. PostGIS persistence and Device.last_seen updates share a transaction. New records return 201; identical retries return 200; conflicting duplicates return 409. See [GPS_INGESTION.md](docs/GPS_INGESTION.md) for firmware payloads, key setup, status codes, migrations, and testing. New committed samples are broadcast over Redis to `/ws/vehicles/`; exact retries emit no event. See [REALTIME.md](docs/REALTIME.md) for the protocol and delivery limits.

## Template UI foundation

Shared templates live in `templates/base/`, reusable partials in `templates/partials/`, and authored assets in `static/css/app.css` and `static/js/app.js`. See [UI.md](docs/UI.md) for blocks, partial inputs, navigation, browser APIs, accessibility, local assets, and validation. The passenger home builds on this foundation at `/app/`; see [PASSENGER_HOME.md](docs/PASSENGER_HOME.md) for location consent, real nearby search, availability notices, and empty/loading/error handling. The [live tracking page](docs/LIVE_TRACKING.md) is available at `/app/live/`. Route browsing, booking, and ticket pages remain future work.

## Runtime entry points

After database provisioning and applying the initial account migration:

```bash
python manage.py runserver
# Open /app/ (sign-in required); the root URL has no landing page.
# ASGI alternative:
daphne -b 127.0.0.1 -p 8000 config.asgi:application
# Worker wiring (no application tasks exist yet):
celery -A config worker --loglevel=info
```

HTTP runs through Django. ASGI exposes `/ws/vehicles/` behind origin validation and session authentication, using Redis for cross-process fanout. Celery result storage is disabled because there are no task-result requirements.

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

## Development GPS simulator

Use the Python-only [GPS device simulator](docs/GPS_SIMULATOR.md) to send synthetic packets about every three seconds and exercise the live map. Development/demo use only; provision a dedicated demo vehicle and GPS device.

## Trip seat states

The session-protected `GET /api/v1/trips/<trip_id>/seats/` endpoint returns seat layout, physical state, booking state, final state and per-seat fare. `get_trip_seat_states(trip)` resolves blocked seats before active bookings in one ORM query. Physical state remains `UNKNOWN` until vision integration. The new Booking model supplies reservation state; booking/payment mutation APIs are still future work. See [SEAT_STATES.md](docs/SEAT_STATES.md) for the response contract, policy, migrations and tests.

The passenger [seat-selection page](docs/SEAT_SELECTION.md) at `/app/trip/<trip_id>/seats/` renders the configured bus layout with an aisle, local single-seat selection and fare summary. Its reusable Django Template component also supports read-only operator monitoring. Continue Booking opens the Django checkout flow.

The [safe booking API](docs/BOOKINGS.md) at `POST /api/v1/bookings/` creates pending reservations under transaction row locks and a database uniqueness constraint. Pending and confirmed reservations both reserve a seat. Payment methods are prototype choices only; no real payment is processed.

## Booking pages, digital tickets and occupancy

The [Django checkout flow](docs/BOOKING_PAGES.md) at `/app/booking/` connects seat selection, passenger details, prototype payment choice, confirmation and owner-only [digital tickets](/app/tickets/). QR codes are generated server-side with Python; no Node.js or real payment integration is required.

The [Raspberry Pi occupancy API and seat reconciliation engine](docs/OCCUPANCY.md) accept device-key-authenticated inference metadata at `POST /api/v1/occupancy/`, preserve reservations, and prevent booking a fresh confidently occupied seat. No raw images or video are accepted or stored. **Computer Vision: Training and Testing. Raspberry Pi: Integration in Progress.**

[Live seat updates](docs/OCCUPANCY_REALTIME.md) stream committed reconciled states through `/ws/occupancy/`. Passenger seat selection automatically clears when the selected seat becomes unavailable; server snapshots recover missed updates without duplicating reconciliation rules in JavaScript.

The [operator overview](docs/OPERATOR_OVERVIEW.md) at `/operator/` provides real-data fleet summaries, current fleet records, GPS preview, activity and status panels. Missing measurements show “No data available”; boarding totals are not inferred from bookings. Frontend examples use Dhaka-area routes plus Mymensingh and Netrokona.
