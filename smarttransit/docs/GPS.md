# GPS history and freshness services

## Scope

`vehicles.VehicleLocation` stores historical GNSS samples. The [hardware ingestion API](GPS_INGESTION.md) now validates and persists device-authenticated samples. Committed samples are broadcast through the [vehicle WebSocket stream](REALTIME.md). The [nearby-vehicle API](NEARBY_VEHICLES.md) filters fresh latest positions in PostGIS. Scheduled stale-device tasks remain future work.

## Fields and time semantics

| Field | Meaning |
| --- | --- |
| `id` | Generated UUID primary key |
| `vehicle` | Protected Vehicle reference; reverse relation `vehicle.locations` |
| `device` | Protected source Device for API data; nullable only for historical/manual rows |
| `location` | WGS84 `PointField`, geography enabled, spatial index enabled |
| `speed_kmh` | Nonnegative decimal speed, two decimal places |
| `heading` | Decimal heading in degrees, `0 <= heading < 360`, two decimal places |
| `satellites` | Optional nonnegative satellite count |
| `hdop` | Optional nonnegative decimal quality measurement, two decimal places |
| `gps_fix` | Hardware fix flag; defaults to false |
| `gps_timestamp` | Capture time reported by the GNSS hardware |
| `received_at` | Server-controlled packet receipt time |

GNSS capture time and server receipt time are independent. A packet captured an hour ago and uploaded now remains an hour-old position, even though its device has just communicated. Never fill `received_at` from the hardware timestamp.

`received_at` defaults to Django's current time when a model instance is constructed. The ingestion view captures server time before authentication/body validation and explicitly passes it to persistence. Future queued ingestion must preserve that initial receipt time. Do not expose receipt time as a device-writable serializer field. Model field validators require aware datetime values; hardware API parsing also requires explicit UTC offsets.

Clock skew is possible, so there is no database constraint forcing capture time to precede receipt time. Suspicious future samples remain distinguishable and are excluded by the normal latest-position service. Both timestamps use Django's timezone-aware storage, with local display handled separately.

Coordinates are longitude first, latitude second. Model validation rejects invalid WGS84 points. Call `full_clean()` at application boundaries; Django `save()` does not automatically run it. PostGIS executes spatial distance/radius operations. See [DATABASE.md](DATABASE.md).

Speed and HDOP use six total digits and two decimal places (`0` to `9999.99`); heading uses five total digits and two decimal places (`0` to `359.99`). These represent storage/validation ranges, not claims about achievable bus speed or GNSS quality. Database checks reject invalid numeric ranges and non-finite numeric values. Optional quality measurements use null when unavailable, rather than invented values.

## Indexes and latest positions

- A primary-key B-tree indexes the UUID.
- B-trees independently index `gps_timestamp` and `received_at` for history/time-window work.
- PostGIS creates a spatial GiST index for `location`.
- `gps_vehicle_latest_idx` indexes `(vehicle, gps_timestamp DESC, received_at DESC, id DESC)`.
- `gps_vehicle_fix_latest_idx` indexes the same columns only for `gps_fix=True` rows.

The composite indexes' leading vehicle column covers vehicle lookups; a redundant standalone foreign-key index is intentionally disabled. The full and partial indexes support diagnostic and valid-fix reads respectively. There is no unique constraint on `(vehicle, gps_timestamp)` because distinct trackers may report the same capture time. API idempotency is enforced by the conditional unique `(device, gps_timestamp)` constraint for sourced rows. Historical rows without a device remain compatible.

`get_latest_vehicle_location()` performs one ordered, limited database query rather than loading or sorting a vehicle's history in Python. It orders by capture time, then receipt time, then UUID for deterministic ties. It returns a history row, not a separately maintained current-position record.

```python
from apps.vehicles.services import get_latest_vehicle_location, is_gps_stale

latest = get_latest_vehicle_location(vehicle)  # Vehicle instance or UUID
stale = is_gps_stale(latest)
```

Default reads require a valid fix, exclude timestamps beyond the future-clock tolerance, and exclude packets whose receipt time is after the reference time. `require_fix=False` includes no-fix observations for diagnostics. `at=aware_datetime` permits reproducible/as-of reads; it applies to receipt time as well as the future capture-time bound. No eligible row returns `None`. A stale last-known valid fix can still be returned; callers must check its freshness before presenting it as live. Seeing a new no-fix packet does not erase the last valid fix.

## Stale detection

Environment settings:

```dotenv
GPS_STALE_AFTER_SECONDS=120
GPS_FUTURE_TOLERANCE_SECONDS=30
```

The stale threshold must be positive; clock tolerance may be zero. The defaults are initial configurable policies to validate against real hardware and operating conditions.

`is_gps_stale(location, at=None, stale_after=None)` returns true for no sample, no fix, no capture time, excessive future capture time, or capture age **at least** the stale threshold. A future capture within the configured tolerance is accepted. It uses GNSS age; a fresh upload cannot refresh old GPS data. `stale_after` may override the policy with a positive `timedelta`. Explicit reference times must be timezone-aware.

## Device last seen

```python
from apps.devices.services import get_device_last_seen, mark_device_seen

changed = mark_device_seen(device, seen_at=server_received_at)
last_seen = get_device_last_seen(device)
```

`mark_device_seen()` accepts a Device instance or primary key and atomically updates an active device only if its previous receipt time is null or older. A single conditional SQL update prevents delayed/concurrent updates from moving `last_seen` backward. Omitting `seen_at` uses server time. Never supply GNSS time or client-controlled values. The function returns whether the row advanced; false can mean unchanged, inactive, or unknown. When passed a Device instance, its in-memory `last_seen` is updated only if the write advances it.

`get_device_last_seen()` reads the authoritative database value, returns null for a known never-seen device, and raises `Device.DoesNotExist` for an unknown identifier. This avoids confusing unknown devices with known devices that have not communicated.

These are trusted server-side helpers, not authentication mechanisms. The hardware ingress authenticates the device key, rechecks its current vehicle assignment and key state under locks, and coordinates location persistence/last-seen updates in one transaction. A recently seen device may still have stale/no GPS data; a usable GNSS fix is not proof that every associated device is online.

## Migration and tests

GPS history is introduced in `vehicles/0002_vehiclelocation.py`; `vehicles/0003_vehiclelocation_device_and_more.py` adds source-device attribution and deduplication. Device public key IDs are added through `devices/0002_device_key_id.py`. Apply it only against the configured PostGIS database:

```bash
python manage.py migrate
python manage.py check
python manage.py test tests.test_gps_validation tests.test_gps_persistence
```

`test_gps_validation` runs without database access. `test_gps_persistence` requires PostGIS and checks timestamp separation, late uploads, invalid/future fixes, deterministic ties, one-query latest reads, numeric constraints, spatial queries, deletion protection, and monotonic device receipt times. Use the [development database setup](DATABASE.md) before running persistence tests. Ordinary SQLite cannot verify this model's geography storage and indexes.
