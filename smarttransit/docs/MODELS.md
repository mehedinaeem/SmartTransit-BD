# Transport model foundation

## Scope and ownership

| Model | Django app | Key fields and relationships |
| --- | --- | --- |
| `Vehicle` | `vehicles` | UUID primary key, vehicle code, registration number, capacity, status, active flag, creation/update timestamps |
| `Seat` | `vehicles` | Vehicle, seat code, one-based row/column, manual blocked flag |
| `Device` | `devices` | Vehicle, type, unique identifier, public key UUID, secret hash, active flag, nullable last-seen time, creation timestamp |
| `Route` | `routes` | Name, origin/destination labels, active flag |
| `Stop` | `routes` | Route, name, WGS84 geography point, one-based sequence |
| `Trip` | `trips` | Vehicle, route, departure, expected/actual arrival, status |
| `VehicleLocation` | `vehicles` | UUID, Vehicle, optional legacy/source Device, geography point, GNSS measurements, capture time and server receipt time |

Vehicle and VehicleLocation use UUID primary keys; other models use Django's default BigAutoField primary key. Vehicle UUIDs are generated independently with `uuid.uuid4`; human-facing codes such as `BUS-06` are separate identifiers. Seat describes a physical position in a vehicle, not a booking or trip-specific reservation.

## Database guarantees

- Vehicle codes and registration numbers are unique case-insensitively. Capacity must be at least one.
- Device identifiers are globally unique, case-sensitive opaque identifiers. Device types are limited to `GPS_TRACKER` and `RASPBERRY_PI`. Multiple devices of a type may be attached to a vehicle for replacement/redundancy workflows.
- A route's combined name, origin, and destination are unique case-insensitively. Different named services may share endpoints; reversed endpoints are a different route description. Circular routes are not prohibited.
- Stop sequence is positive and unique within its route. Stop names are not unique: a route may revisit a named location.
- Seat codes are unique case-insensitively within a vehicle. A physical `(vehicle, row, column)` position is also unique. Rows and columns start at one. Different vehicles may each have an `A1` seat.
- A vehicle may have only one non-cancelled trip at a given departure time. Cancelling a trip releases that exact departure slot.
- Expected arrival must follow departure. Actual arrival may be null, but cannot precede departure. A completed trip requires actual arrival.
- Vehicle and trip status values are constrained at the database level as well as through Django choices.

These uniqueness and check constraints are part of the migrations and apply to concurrent writes, not merely form validation. Indexes support fleet status, route browsing, trip departure/status filtering, device type/health, and spatial stop queries. Foreign keys are indexed by Django; unique constraints also create indexes, avoiding a duplicate vehicle/departure index.

## Status semantics

Vehicle statuses are `AVAILABLE`, `IN_SERVICE`, `MAINTENANCE`, and `RETIRED`; the default is `AVAILABLE`. The independent `active` flag controls whether an asset is enabled. No dispatch transitions or automatic synchronization of status/active values are implemented.

Trip statuses are `SCHEDULED`, `IN_PROGRESS`, `COMPLETED`, and `CANCELLED`; the default is `SCHEDULED`. Actual arrival is optional until a trip is completed. State-transition services will be introduced later.

## Spatial stops

`Stop.location` is `PointField(srid=4326, geography=True, spatial_index=True)`. Coordinates use longitude first, latitude second. Model/Admin validation rejects empty, non-finite, three-dimensional, wrong-SRID, and out-of-range WGS84 input. PostGIS stores the points and executes distance/radius queries in meters; no geographic distance is calculated manually in Python.

Django `save()` does not automatically run `full_clean()`. Application ingestion/services must call validation before persistence, particularly for coordinate ranges: PostGIS geography may normalize invalid coordinate input, so a database geography type alone does not validate the original payload. Raw SQL/bulk writes require equivalent boundary validation. The integration tests exercise actual PostGIS storage and `dwithin`/`Distance` queries. See [DATABASE.md](DATABASE.md).

## Device secrets

A device defaults to an unusable key. Its raw secret and stored hash are absent from Admin forms and list pages. Trusted provisioning code can set a securely generated secret using Django's established password hashing functions:

```python
import secrets

raw_key = secrets.token_urlsafe(32)
device.set_key(raw_key)
device.save(update_fields=["device_key_hash"])
# Deliver raw_key to the authorized device through the provisioning channel once.
# Do not print, log, commit, or persist raw_key in an application record.
```

`set_key()` requires 32 to 256 non-padding characters and changes the in-memory hash; saving is explicit. `check_key()` verifies against that hash and refuses inactive devices. The hardware API uses an indexed public `key_id` UUID followed by a dot and the secret. `rotate_device_key` provisions a new secret without changing activation/assignment. Existing hashes survive the key-ID backfill migration. See [GPS_INGESTION.md](GPS_INGESTION.md). There is no public provisioning endpoint or automated key-delivery channel.

## Relationships and deletion

Seats, devices, trips, and location history protect their referenced vehicle from deletion. Sourced GPS history also protects its source Device. Trips protect their route. Stops belong to a route and cascade when an unused route is deleted; a route referenced by trips remains protected. Use active/status flags to disable assets instead of deleting operational history.

## Administration

All seven transport models are registered in Django Admin. VehicleLocation history is view-only in Admin; it cannot be manually added, changed, or deleted there. Vehicles include a seat inline. Foreign-key autocomplete and related-object loading support practical browsing. Stop administration uses Django's GIS widget. Device hashes are not displayed, and timestamps/last-seen fields that are server-managed are read-only in Admin. Existing ADMIN-only access remains in effect.

## Deliberately deferred rules

The exact-departure uniqueness constraint does not prevent overlapping trip time windows. Dispatch scheduling will need a separately designed concurrency-safe overlap policy. Seat count versus capacity is a cross-record rule and will need transactional seat-layout management. There are no route/operator assignment relationships yet; operator scope helpers continue to deny route/trip management without trusted scope grants. Hardware GPS ingestion is now implemented through a transactionally validated service. Live broadcasting is documented in [REALTIME.md](REALTIME.md). Booking locks, occupancy reconciliation, and status-transition workflows remain future work. GPS history and latest-position/freshness/device-last-seen services are documented in [GPS.md](GPS.md).

## Migrations and tests

From `smarttransit/`, once the configured PostGIS service is reachable:

```bash
source .venv/bin/activate
docker compose up -d --wait
python manage.py check_postgis
python manage.py makemigrations --check
python manage.py migrate
python manage.py check
python manage.py test tests
```

Initial migrations exist in `vehicles`, `devices`, `routes`, and `trips`, in addition to `accounts`. Creating migration files is separate from applying them to a running database. Full tests require a PostgreSQL role that can create Django's temporary test database and enable its PostGIS extension.

Database-free tests can run independently:

```bash
python manage.py test tests.test_foundation tests.test_configuration tests.test_model_validation tests.test_gps_validation
```

`tests/test_transport_models.py` contains database integration tests for identifier/seat/stop/trip uniqueness, check constraints, geography storage and distances, deletion protection, persistent device hashes, timestamps, and Admin pages. Do not substitute ordinary SQLite for these spatial and PostgreSQL constraint tests.
