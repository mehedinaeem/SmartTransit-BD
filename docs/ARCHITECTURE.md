# SmartTransit BD — Planned Architecture

## Scope and status

SmartTransit BD is planned as an IoT and computer vision based public transport platform for Bangladesh. This document describes intended boundaries and implementation phases; it does not claim that any component exists or is production ready.

The initial deliverable is a repository scaffold. Route management, passenger interfaces, dashboards, tracking, and occupancy features require later requirements and implementation work.

## System overview

```mermaid
flowchart TD
    GPS[GNSS / GPS] --> ESP[ESP32 + A7670E 4G]
    ESP -->|Authenticated HTTPS telemetry| API[Django REST Framework API]
    Camera[Vehicle camera] --> Pi[Raspberry Pi: YOLO seat pipeline]
    Pi -->|Authenticated HTTPS occupancy summaries| API
    Web[Next.js frontend] -->|HTTPS REST| API
    API --> DB[(PostgreSQL + PostGIS)]
    API -->|Enqueue asynchronous work| Redis[(Redis)]
    Redis --> Workers[Celery workers]
    Workers --> DB
    API -->|Publish committed updates| Redis
    Redis --> Channels[Django Channels / ASGI]
    Channels -->|Authorized WebSocket updates| Web
```

This is a logical view. Redis channel layers and Celery queues have separate responsibilities; isolation and persistence settings must be selected during platform setup. Raspberry Pi connectivity may use a dedicated modem or a shared vehicle network; the hardware topology remains open.

## Component responsibilities

### Frontend — `frontend/`

- Next.js and TypeScript will provide the web application foundation.
- Tailwind CSS and shadcn/ui will support a shared component system; Lucide React and Framer Motion will supply icons and purposeful animation.
- TanStack Query will own remote server state; Zustand will hold small client-only state. Avoid duplicating API cache data in Zustand.
- Zod will validate client inputs and external payload boundaries. Backend validation remains authoritative.
- Select MapLibre GL JS or Leaflet after reviewing map requirements and target devices. OpenStreetMap supplies geographic data; choose a tile provider with appropriate capacity, attribution, and usage terms before rollout.
- Recharts will visualize aggregate operational data when requirements are defined.

Design for mobile connections, accessible interaction, and Bangla/English localization. Define timezone and display conventions explicitly; store timestamps in UTC and display local times using `Asia/Dhaka` where appropriate.

### Backend — `backend/`

- Django and Django REST Framework will expose versioned APIs and enforce validation, permissions, and domain rules.
- GeoDjango with PostGIS will support spatial storage and queries.
- Django Channels under ASGI will deliver authorized live updates. REST snapshots remain available for initial load and recovery after missed events.
- SimpleJWT is planned for user access and refresh tokens. Token lifetime, refresh behavior, revocation, and browser storage require an explicit security decision.
- Device identity and provisioning are separate from user login. Each device needs its own revocable credentials and a defined association with a vehicle.
- Celery workers will process asynchronous tasks. Tasks must tolerate retries and avoid duplicate effects.

Backend modules and database models will be designed after domain requirements are agreed. Keep APIs and event contracts in `docs/` as they are introduced.

### IoT — `firmware/`

ESP32 firmware will integrate the A7670E 4G modem and a GNSS/GPS source. Confirm the exact module variant, electrical requirements, antenna placement, and GNSS source through hardware validation.

Plan for timestamped position samples, device health, bounded offline buffering, reconnect backoff, and safe replay. Include device identity, schema version, event identifier or sequence, sample time, and measurement quality in the eventual contract. Sampling rates and buffer limits depend on measured bandwidth, power, and freshness requirements.

### Computer vision — `vision/`

A Raspberry Pi and camera will run a YOLO-based pipeline locally. Object detection alone does not establish seat availability: the design must map detections to calibrated seat regions and validate temporal occupancy decisions.

Report derived occupancy summaries with timestamps, confidence or quality indicators, calibration version, and model version. Treat uncertain, obstructed, or stale observations as unknown rather than available. Benchmark the chosen Raspberry Pi, model, camera placement, and operating conditions before choosing an inference rate.

Keep raw video on the device by default. Any recording for model development requires a defined collection purpose, consent/access process, retention period, and deletion procedure. Do not assume cameras capture only empty seats.

## Data flow and contracts

1. Devices collect GNSS measurements or derive occupancy locally.
2. Nodes authenticate to the ingestion API over TLS and send versioned payloads.
3. The backend validates identity, payload size, schema, timestamps, coordinates, and device-to-vehicle association.
4. Accepted events are deduplicated and persisted. Record both capture time and receipt time to distinguish delayed uploads from current observations.
5. Committed changes trigger asynchronous processing and relevant live notifications. Define transaction-to-publication consistency before implementation so failures cannot silently lose updates.
6. Web clients load an authoritative API snapshot and subscribe to permitted updates. Reconnects recover with a new snapshot or a documented cursor protocol.

Historical samples must not overwrite newer current state during replay. Every live status needs a freshness policy; connection loss must not imply an empty vehicle or a valid current location.

Initial ingestion is planned over HTTPS. MQTT is an optional future decision requiring a broker and operational justification, not an assumed dependency. No message schemas or endpoints are implemented in this phase.

## Persistence and infrastructure

| Service | Intended responsibility | Planning considerations |
| --- | --- | --- |
| PostgreSQL + PostGIS | Durable domain records, spatial data, accepted telemetry | Spatial indexes, retention, migrations, backups, restore validation |
| Redis | Channels delivery, Celery broker, optional bounded cache | Queue separation, access controls, memory limits, failure behavior |
| ASGI backend | HTTP APIs and WebSocket connections | Proxy timeouts, health checks, authorization, connection limits |
| Celery workers | Retryable background processing | Idempotency, bounded retries, failure monitoring |
| Frontend | Web application | Environment handling, build validation, accessibility |

PostgreSQL is the durable source of truth. Redis is not the sole store for accepted telemetry. Decide Celery broker durability and whether results need persistence before deploying workers. Add Celery Beat only if scheduled jobs are required.

The root Compose file is intentionally empty. During platform setup, introduce pinned runtime versions, a PostGIS-enabled database image, health checks, named development volumes, and placeholder environment examples. Production deployment topology remains undecided; local Compose is not a production deployment plan.

## Security, privacy, and operations

- Enforce TLS, least privilege, object-level authorization, device credential rotation, and ingestion rate limits.
- Define browser token handling, CORS/CSRF behavior, and WebSocket authentication and origin checks together.
- Store secrets outside source control and redact credentials and personal data from logs.
- Define location and occupancy retention, access roles, and deletion policies before collecting real data.
- Observe ingestion latency, stale devices, reconnects, invalid payloads, queue depth, API failures, and edge inference health.
- Plan database backup and restore exercises, migration rollback or recovery procedures, device update recovery, and incident response.
- Use unit, contract, integration, hardware bench, and representative field tests as the corresponding components are introduced.

## Development phases and acceptance criteria

| Phase | Work | Exit criteria |
| --- | --- | --- |
| 1. Foundation | Agree on domain vocabulary, ownership, architecture decisions, contracts, runtime versions, and pilot constraints | Reviewed architecture decisions and draft telemetry/occupancy contracts; no unresolved foundational ownership questions |
| 2. Platform setup | Initialize Next.js and Django, PostGIS, Redis, ASGI, Celery, environment templates, and CI | Documented clean-machine startup; health checks, migrations, and baseline CI pass without real credentials |
| 3. IoT connectivity | Bench-test ESP32, A7670E, GNSS, provisioning, buffering, and replay | Measured connectivity and location quality; reconnect, duplicate delivery, and power-cycle scenarios satisfy agreed limits |
| 4. Vision validation | Establish consented datasets, seat calibration, model evaluation, and edge deployment | Agreed accuracy, unknown-state handling, latency, and resource targets pass on representative hardware and conditions |
| 5. End-to-end integration | Implement agreed APIs, live delivery, maps, and occupancy presentation | Contract and integration checks pass; stale, out-of-order, offline, and unauthorized cases behave as specified |
| 6. Production readiness | Harden operations, security, privacy, recovery, and rollout | Pilot acceptance, load targets, restore exercise, monitoring, and operational runbooks approved before wider deployment |

Phases 3 and 4 can proceed independently once platform contracts are stable. Numerical targets must be agreed from pilot requirements before acceptance testing; none are claimed by this scaffold.

## Decisions to resolve

- Map library, tile provider, attribution, caching policy, and expected map traffic.
- Runtime versions, package manager, dependency locking, and deployment environment.
- Vehicle/device identity, user roles, provisioning, and credential lifecycle.
- Hardware power budget, GNSS source, connectivity sharing, and installation constraints.
- Telemetry sampling, delivery guarantees, retention, stale thresholds, and bandwidth limits.
- YOLO model/license, seat layout calibration, dataset governance, and inference targets.
- Pilot scope, measurable service objectives, operational ownership, and release criteria.

Record each significant choice with context, alternatives, and consequences in a future `docs/decisions/` directory.
