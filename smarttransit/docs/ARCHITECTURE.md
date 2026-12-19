# SmartTransit BD architecture

## Status and scope

This is a newly written Django-only foundation. All domain apps are empty. No business features, models, migrations, API endpoints, live feeds, or hardware integrations are implemented.

Hardware context supplied by the project owner: the GPS/GNSS prototype is completed, cellular transmission works, computer vision is in training/testing, Raspberry Pi integration is in progress, and full production deployment is incomplete. No previous hardware or application code is imported into this repository; these statuses are context, not verified capabilities of this scaffold.

## Architectural approach

One Django project owns server-rendered HTML, authentication, APIs, domain rules, persistence, and administration. Browser interactions will use progressive enhancement rather than a separate frontend application. No Node.js/npm toolchain or separate JavaScript framework is part of the design.

```text
Passenger / operator browser
    | HTTPS: Django Templates, HTMX, vanilla JS
    | WebSocket: future authorized live streams
    v
Daphne / ASGI -> Django + DRF + Channels
    |                  |                 |
    v                  v                 v
PostgreSQL/PostGIS  Redis channel layer  Redis Celery broker
                                          |
                                          v
                                    Celery workers

ESP32 + A7670E + GNSS --> future authenticated telemetry API
Raspberry Pi + camera --> local YOLO inference --> future occupancy API
```

These are planned runtime flows. The foundation currently wires the components but has no domain handlers or tasks.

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

App URL modules are placeholders and are not mounted. The only current route is Django Admin. An empty root response is intentional; passenger/operator screens will be introduced in their own stages.

## Settings and infrastructure

- `base.py` holds common configuration, environment loading, PostGIS, DRF, Channels, Celery, and static/template paths.
- `development.py` enables local debugging with a clearly development-only secret fallback.
- `production.py` rejects missing or weak secrets, missing explicit hosts, and missing database credentials. It enables HTTPS protections and defaults database TLS to certificate verification.
- Development and production both target PostgreSQL/PostGIS. Native GEOS/GDAL libraries and database provisioning are infrastructure prerequisites, not Python-only dependencies.
- Redis databases separate Channels and Celery namespaces. Choose memory, persistence, and eviction policies deliberately before deployment; use separate instances when necessary.
- Celery accepts JSON and does not store results by default. No background work is scheduled in this stage.
- Database timestamps will be timezone-aware; use UTC storage and `Asia/Dhaka` presentation conventions.

`manage.py check` validates Django configuration without proving that PostgreSQL, PostGIS, Redis, certificates, or devices are operational. Connectivity and extension checks belong to the next stage.

## Web presentation plan

Django Templates will render the initial page and preserve normal form and link behavior. HTMX will enhance partial updates; Alpine.js will handle small local interactions; vanilla JavaScript will handle maps and live events. Bootstrap 5 and restrained custom CSS will provide responsive layouts, with mobile-first passenger pages and responsive desktop-oriented operator pages.

Leaflet will render OpenStreetMap-based maps; Chart.js will render actual operational aggregates. Before adding these libraries, pin versions, vendor browser distributions locally, preserve license notices, and document updates. Select a tile provider and comply with its attribution and usage terms. No browser libraries or production charts are introduced in this foundation.

## Data and security plans

The web interface will use Django sessions and CSRF protections. DRF defaults to authenticated session access; CORS is denied unless origins are explicitly configured. Device authentication must be separate from passenger/operator accounts. Any future token-based API authentication needs a defined client and credential lifecycle before introduction.

Before the first migration, introduce the custom user model in `accounts` and configure `AUTH_USER_MODEL`. Then define vehicle/device identity, route geometry, trips, seats, and booking constraints. PostgreSQL will be the durable source of truth; Redis must not be the only copy of accepted telemetry or bookings.

Future telemetry must record GNSS capture time and server receipt time separately, validate coordinates and measurement quality, and handle duplicates, offline replay, stale updates, and device-to-vehicle authorization. Nearby queries must use PostGIS spatial queries rather than scanning all vehicles in Python.

Vision processing should stay on the Raspberry Pi and send minimum required seat observations with confidence, timestamp, and model/calibration versions. Do not retain raw passenger video by default. Collection, access, and retention rules must precede any training-data capture.

Seat state and booking decisions will be authoritative in Django, combining manual blocks, physical observations, and active reservations. Booking writes will require database transactions, row locking, and database constraints. No real payment gateway is in the foundation scope.

## Development and validation phases

| Phase | Deliverable | Validation gate |
| --- | --- | --- |
| 1. Foundation | This project, empty apps, settings and docs | Django system check passes; foundation tests pass; no application models or business routes |
| 2. Infrastructure | PostgreSQL/PostGIS and Redis provisioned | Spatial extension/query and Redis connectivity verified against the intended environment |
| 3. Models | Custom user first, then reviewed domain schema | Initial migrations reviewed and applied on a clean database; constraints tested |
| 4. Templates | Passenger/operator layouts and local browser assets | Responsive and accessible pages with real empty states; no invented operational data |
| 5. Live location | Device-authenticated GPS API, Channels, maps, nearby search | Invalid, replayed, stale and unauthorized inputs tested; PostGIS query behavior and reconnects verified |
| 6. Trips and booking | Route/trip/seat flows, reservations, QR tickets | Transaction and concurrency tests prevent duplicate reservations; prototype payment choices clearly labeled |
| 7. Vision | Occupancy API, seat reconciliation, live updates | Model quality, uncertain observations, stale feeds and seat precedence validated |
| 8. Operations | Reports, moderation, permissions, alerts, analytics | Authorization and privacy tests; charts use only available records |
| 9. Deployment | Field integration, monitoring, recovery and release process | Representative field tests, load tests, database restore, deployment checks and release approval |

At every implemented stage, run `python manage.py check`, applicable migration checks, and the relevant test suite. Database-dependent checks require the provisioned PostGIS database. No database is created or migrated in this foundation stage.

## Open decisions

- Domain vocabulary, custom account identifiers, operator boundaries and access roles.
- Runtime infrastructure versions, deployment topology, TLS termination and secret management.
- Device provisioning, connectivity sharing, power constraints and update recovery.
- Sampling rates, freshness thresholds, replay guarantees and retention limits.
- YOLO model/license, seat-region calibration, edge performance and accuracy targets.
- Browser library versions, local asset update process, map tile provider and attribution.
- Pilot acceptance criteria, measurable service objectives, backups and incident ownership.

Record significant choices in future architecture decision records before implementing dependent features.
