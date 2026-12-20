# SmartTransit BD architecture

## Status and scope

This is a newly written Django-only foundation. The accounts app provides the custom User, initial migration, session login/logout, profile, and reusable role/ownership/scope permissions. Vehicle, Seat, Device, Route, Stop, Trip, and VehicleLocation models now provide the transport data foundation. [GPS.md](GPS.md) documents separate GNSS/server timestamps, indexed latest-position reads, stale detection, and monotonic device last-seen updates. The device-only [GPS ingestion API](GPS_INGESTION.md) persists real packets with device provenance, replay handling, and transactional receipt updates. Committed GPS samples feed the session-authenticated [vehicle WebSocket stream](REALTIME.md) through Redis. The [passenger live map](LIVE_TRACKING.md) combines that stream with database snapshots, ordered stops, and browser-only geolocation. Booking flows remain future work. See [MODELS.md](MODELS.md) for the schema and constraints. Infrastructure endpoints provide Django liveness, the OpenAPI schema, and locally served Swagger UI.

Hardware context supplied by the project owner: the GPS/GNSS prototype is completed, cellular transmission works, computer vision is in training/testing, Raspberry Pi integration is in progress, and full production deployment is incomplete. No previous hardware or application code is imported into this repository; these statuses are context, not verified capabilities of this scaffold.

## Architectural approach

One Django project owns server-rendered HTML, authentication, APIs, domain rules, persistence, and administration. Browser interactions will use progressive enhancement rather than a separate frontend application. No Node.js/npm toolchain or separate JavaScript framework is part of the design.

```text
Passenger / operator browser
    | HTTPS: Django Templates, HTMX, vanilla JS
    | WebSocket: session-authenticated vehicle stream
    v
Daphne / ASGI -> Django + DRF + Channels
    |                  |                 |
    v                  v                 v
PostgreSQL/PostGIS  Redis channel layer  Redis Celery broker
                                          |
                                          v
                                    Celery workers

ESP32 + A7670E + GNSS --> device-authenticated telemetry API
Raspberry Pi + camera --> local YOLO inference --> future occupancy API
```

GPS ingestion and vehicle broadcasting are implemented. The transaction service schedules publication after commit; a separate publisher handles bounded Redis retries. Consumers handle session authorization, group membership, protocol validation, and forwarding only. Occupancy ingestion and background application tasks remain planned.

## Project boundaries

| Directory | Future responsibility |
| --- | --- |
| `config/` | Environment settings, project URLs, ASGI/WSGI, Celery |
| `apps/accounts/` | Custom user design, session authentication, roles and permissions |
| `apps/vehicles/` | Vehicle records, GNSS samples, spatial discovery |
| `apps/routes/` | Routes, stops, spatial route geometry |
| `apps/trips/` | Vehicle assignments and trip lifecycle |
| `apps/bookings/` | Transaction-safe reservations and booking lifecycle |
| `apps/tickets/` | Ticket references and QR ticket presentation |
| `apps/occupancy/` | Seat observations and authoritative reconciled state |
| `apps/devices/` | Device provisioning, credentials, associations and health |
| `apps/alerts/` | Actionable operational alerts |
| `apps/community/` | Transport reports and moderation |
| `apps/dashboard/` | Passenger/operator page composition and real-data summaries |
| `templates/` | Shared, passenger, and operator Django templates |
| `static/` | Locally served styles, scripts, icons, images, and future vendored assets |
| `firmware/` | New ESP32/modem/GNSS code when hardware integration starts |
| `vision/` | New Raspberry Pi inference and calibration code |
| `tests/` | Cross-cutting foundation and later integration tests |

The accounts URL module is mounted for session login/logout and `/app/profile/`; the dashboard URL module provides the passenger home at `/app/` using consent-based browser geolocation and the [PostGIS nearby endpoint](NEARBY_VEHICLES.md). It also provides `/app/live/` and authenticated map snapshots. Other app URL modules remain placeholders. Infrastructure routes are Django Admin, `/api/health/`, `/api/schema/`, and `/api/docs/`. An empty root response is intentional; passenger/operator screens will be introduced in their own stages.

## Settings and infrastructure

- `base.py` holds common configuration, environment loading, PostGIS, DRF, Channels, Celery, and static/template paths.
- `development.py` reads the typed `DJANGO_DEBUG` flag. Every environment requires `DJANGO_SECRET_KEY`; there is no built-in secret fallback. `python-dotenv` loads project `.env` values without replacing process environment values.
- `production.py` rejects missing or weak secrets, missing explicit hosts, and missing database credentials. It enables HTTPS protections and defaults database TLS to certificate verification.
- Development and production both target PostgreSQL/PostGIS. Native GEOS/GDAL libraries and database provisioning are infrastructure prerequisites, not Python-only dependencies.
- `REDIS_URL` configures Channels and Celery by default, with optional `CHANNEL_REDIS_URL` and `CELERY_BROKER_URL` overrides. No Redis URL is hardcoded in settings. Choose memory, persistence, and eviction policies deliberately before deployment; use separate instances when necessary.
- Celery accepts JSON and does not store results by default. No background work is scheduled in this stage.
- Database timestamps will be timezone-aware; use UTC storage and `Asia/Dhaka` presentation conventions.

`manage.py check` validates Django configuration without proving that PostgreSQL, PostGIS, Redis, certificates, or devices are operational. The development Compose setup supplies PostgreSQL/PostGIS and Redis without containerizing Django. Run `python manage.py check_postgis` to verify the configured Django connection, extension, geography distances, and radius queries. The command is read-only and independent of application migrations. See [DATABASE.md](DATABASE.md).

## Web presentation plan

The [template UI foundation](UI.md) supplies mobile-first passenger and responsive desktop-oriented operator shells, shared feedback/navigation partials, Bootstrap 5, and restrained custom CSS. HTMX is wired for future partial updates, Alpine.js handles local state, and vanilla JavaScript handles feedback/CSRF/request lifecycles. Normal forms and links retain Django behavior. The [passenger home](PASSENGER_HOME.md) implements real PostGIS nearby search after location permission. The live map consumes Channels events and snapshots. Ticketing and booking remain future work.

Leaflet will render OpenStreetMap-based maps; Chart.js will render actual operational aggregates. When adding map/chart libraries, pin versions, vendor browser distributions locally, preserve license notices, and document updates. Select a tile provider and comply with its attribution and usage terms. Bootstrap, HTMX, and Alpine browser assets are vendored locally with licenses and a version/checksum manifest. No maps or production charts are introduced yet. Swagger UI assets are installed locally using drf-spectacular-sidecar.

## Data and security plans

The web interface will use Django sessions and CSRF protections. DRF defaults to authenticated session access; CORS is denied unless origins are explicitly configured. Device authentication must be separate from passenger/operator accounts. Any future token-based API authentication needs a defined client and credential lifecycle before introduction.

`AUTH_USER_MODEL` is configured as `accounts.User` before the first migration. The initial account migration is committed, with role/flag consistency and case-insensitive email uniqueness constraints. [ACCOUNTS.md](ACCOUNTS.md) defines session authentication and the permission policy. Vehicle/device identity, spatial stops, trips, and physical seats are now modeled with database constraints. Booking/reservation constraints and operator assignment relationships remain future work. PostgreSQL will be the durable source of truth; Redis must not be the only copy of accepted telemetry or bookings.

GPS history now records GNSS capture time and server receipt time separately and validates coordinates and measurements. Latest-position reads handle out-of-order capture times and a bounded future-clock tolerance. Hardware ingress now enforces source-device/capture-time idempotency, bounded new-packet age/future skew, exact retry acknowledgement, authenticated current device-to-vehicle association, and server-controlled receipt times. Real board/modem field testing remains separate from the server integration tests. Nearby queries must use PostGIS spatial queries rather than scanning all vehicles in Python.

Vision processing should stay on the Raspberry Pi and send minimum required seat observations with confidence, timestamp, and model/calibration versions. Do not retain raw passenger video by default. Collection, access, and retention rules must precede any training-data capture.

Seat state and booking decisions will be authoritative in Django, combining manual blocks, physical observations, and active reservations. Booking writes will require database transactions, row locking, and database constraints. No real payment gateway is in the foundation scope.

## Development and validation phases

| Phase | Deliverable | Validation gate |
| --- | --- | --- |
| 1. Foundation | This project, empty apps, settings and docs | Django system check passes; foundation tests pass; transport view/API routes are still absent; health/schema/docs endpoint tests pass |
| 2. Infrastructure | Development PostGIS/Redis Compose configuration and a read-only spatial verification command | Spatial extension/query and Redis connectivity verified against the intended environment |
| 3. Models | Custom user first, then reviewed domain schema | Initial migrations reviewed and applied on a clean database; constraints tested |
| 4. Templates | Passenger/operator layouts and local browser assets | Responsive and accessible pages with real empty states; no invented operational data |
| 5. Live location | Device-authenticated GPS API, Channels, maps, nearby search | Invalid, replayed, stale and unauthorized inputs tested; PostGIS query behavior and reconnects verified |
| 6. Trips and booking | Route/trip/seat flows, reservations, QR tickets | Transaction and concurrency tests prevent duplicate reservations; prototype payment choices clearly labeled |
| 7. Vision | Occupancy API, seat reconciliation, live updates | Model quality, uncertain observations, stale feeds and seat precedence validated |
| 8. Operations | Reports, moderation, permissions, alerts, analytics | Authorization and privacy tests; charts use only available records |
| 9. Deployment | Field integration, monitoring, recovery and release process | Representative field tests, load tests, database restore, deployment checks and release approval |

At every implemented stage, run `python manage.py check`, applicable migration checks, and the relevant test suite. Database-dependent checks require the provisioned PostGIS database. Migration execution requires the configured PostGIS service. Do not treat a generated migration as proof it has been applied.

## Open decisions

- Transport domain vocabulary, operator assignment relationships and scope boundaries; the account role policy is defined in ACCOUNTS.md.
- Runtime infrastructure versions, deployment topology, TLS termination and secret management.
- Device provisioning, connectivity sharing, power constraints and update recovery.
- Sampling rates, freshness thresholds, replay guarantees and retention limits.
- YOLO model/license, seat-region calibration, edge performance and accuracy targets.
- Browser library versions, local asset update process, map tile provider and attribution.
- Pilot acceptance criteria, measurable service objectives, backups and incident ownership.

Record significant choices in future architecture decision records before implementing dependent features.
