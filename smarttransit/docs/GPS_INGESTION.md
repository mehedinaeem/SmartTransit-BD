# Hardware GPS ingestion

## Endpoint

`POST /api/v1/vehicles/location/` accepts JSON from an ESP32/A7670E/GNSS GPS tracker. Hardware authentication is independent of passenger/operator sessions, JWT, and Django Admin login. New samples publish a [vehicle location WebSocket event](REALTIME.md) after the database transaction commits. Exact retries emit no event. Redis delivery is best effort; broker outages do not undo accepted telemetry. No Celery tasks are dispatched.

## Register and provision hardware

1. In Django Admin, create the real Vehicle and an associated active Device of type `GPS_TRACKER`. Use its actual vehicle code, registration, capacity, and hardware identifier. No default vehicles, devices, or credentials are seeded.
2. Apply migrations, then explicitly provision or rotate the device's secret from the server terminal:

```bash
source .venv/bin/activate
python manage.py migrate
python manage.py rotate_device_key ESP32-06
```

The command prints a single credential to copy securely into that device's configuration:

```text
<public-key-UUID>.<secret>
```

Send the **whole value** in `X-Device-Key`. The UUID is the Device's read-only `key_id`, not its database primary key, device identifier, vehicle code, or vehicle UUID. It selects one indexed device record; the secret is verified with Django's existing salted password-hashing functions. There is no scan over every device and no stored plaintext or fast secret fingerprint. Newly created devices have unusable secrets until provisioned.

Rotation changes the secret hash and invalidates previous credentials; it does not silently activate disabled devices or reassign vehicles. The command's output is a secret: do not commit it, put it in a URL, or include it in routine logs. The public `key_id` is visible in Django Admin, but raw secrets and their hashes are not displayed there.

Existing Device records receive distinct public UUIDs through a nullable/backfill/non-null migration; their existing secret hashes remain unchanged. If the raw secret is already configured on a device, prefix it with that device's new public UUID and a dot. If the raw secret is unavailable, rotate it using the command.

## Packet contract

Headers:

```text
Content-Type: application/json
X-Device-Key: <public-key-UUID>.<secret>
```

Example shape:

```json
{
  "vehicle_id": "BUS-06",
  "latitude": 24.7441,
  "longitude": 90.4093,
  "speed": 32.5,
  "heading": 148.2,
  "satellites": 11,
  "hdop": 0.9,
  "gps_fix": true,
  "timestamp": "2026-12-19T12:30:00Z"
}
```

Replace the example timestamp with the actual GNSS capture time. Reusing a historical example unchanged will be rejected as stale unless it identifies an already saved identical sample.

| Field | Validation |
| --- | --- |
| `vehicle_id` | Required vehicle code, max 32 characters; case-insensitive lookup; must exist, be active, and match the authenticated device's current assignment |
| `latitude` | Finite number from -90 to 90; booleans are rejected |
| `longitude` | Finite number from -180 to 180; booleans are rejected |
| `speed` | Required nonnegative decimal, maximum 9999.99, at most two decimal places; stored as `speed_kmh` |
| `heading` | Required decimal from 0 through 359.99, at most two decimal places |
| `satellites` | Optional/null whole number from 0 through 32767 |
| `hdop` | Optional/null nonnegative decimal, maximum 9999.99, at most two decimal places |
| `gps_fix` | Required JSON boolean `true`; strings, integers, false, and null do not establish a valid fix |
| `timestamp` | Required ISO 8601 capture timestamp with `Z` or an explicit UTC offset; naive timestamps are rejected |

Unknown fields are rejected. In particular, a device cannot supply `received_at`, a source Device ID, a location UUID, or arbitrary model fields. Source identity comes from authentication. Speed/quality upper bounds reflect the existing storage ranges, not claims about physical bus performance.

The server captures receipt time before authentication/body validation and stores the GeoDjango point as `Point(longitude, latitude, srid=4326)`. `gps_timestamp` is the GNSS time; `received_at` is the server receipt time. They are never substituted for one another. Responses use UTC timestamps and numeric measurements.

## Freshness, retries, and transactions

```dotenv
GPS_MAX_PACKET_AGE_SECONDS=300
GPS_FUTURE_TOLERANCE_SECONDS=30
GPS_STALE_AFTER_SECONDS=120
```

- A **new** sample at least 300 seconds old is rejected by default. A new capture more than 30 seconds ahead of receipt time is rejected. Both policies are configurable.
- The 120-second display freshness policy remains separate from admission: a delayed sample can be accepted for history within the admission window while still being stale for live presentation.
- Packet identity is `(authenticated device, GNSS timestamp)`. Retrying identical normalized data returns the original row. Use the original GNSS timestamp on retries; never replace it with upload time to make old coordinates look fresh.
- A known identical retry is acknowledged even after the age window, without changing its saved capture or original receipt timestamp. Only the authenticated device's receipt-based `last_seen` may advance.
- Changed vehicle/coordinates/measurements for an already used device/timestamp produce a conflict. Distinct trackers may report at the same timestamp. Devices sampling multiple times per second must include the actual distinct capture-time precision.
- Authentication/assignment, vehicle activation, and key rotation state are rechecked under row locks. Writes lock Vehicle then Device consistently. A conditional database unique constraint independently enforces source-device/capture-time uniqueness.
- Location creation and monotonic Device.last_seen update share one transaction. Failure rolls both back. Invalid/stale new samples, false fixes, unauthorized associations, and conflicting duplicates do not update last_seen. This endpoint is not a general no-fix heartbeat endpoint.

Historical/manual rows without a source device remain valid. API-created rows always record the authenticated Device. The source-device foreign key protects authentication provenance from deletion. Latest-position services continue ordering by GNSS capture time, so late uploads do not replace newer fixes.

## Responses

New samples return **201**. Identical retries return **200** with `duplicate: true`:

```json
{
  "success": true,
  "vehicle_id": "BUS-06",
  "received_at": "2026-12-19T12:30:01Z",
  "duplicate": false,
  "location": {
    "id": "11111111-1111-4111-8111-111111111111",
    "latitude": 24.7441,
    "longitude": 90.4093,
    "speed_kmh": 32.5,
    "heading": 148.2,
    "satellites": 11,
    "hdop": 0.9,
    "gps_fix": true,
    "gps_timestamp": "2026-12-19T12:30:00Z",
    "received_at": "2026-12-19T12:30:01Z"
  }
}
```

This is illustrative output, not a seeded record. Top-level `received_at` describes this request; `location.received_at` describes the stored sample's first receipt. They differ on retries. Secrets and hashes never appear in the acknowledgement.

Errors use `success: false` and `error.code` plus `error.details`:

| Status | Code / meaning |
| --- | --- |
| 400 | `invalid_packet`: field validation, missing fix, unknown fields, or missing/naive timestamp |
| 400 | `parse_error`: malformed JSON |
| 400 | `stale_packet`: unseen capture outside the admission age window |
| 400 | `future_timestamp`: excessive future clock skew |
| 401 | `not_authenticated` / `authentication_failed`: missing, malformed, unknown, wrong, inactive, or revoked device credential |
| 403 | `permission_denied`: wrong device type, disabled vehicle, or incorrect vehicle association |
| 404 | `not_found`: authenticated device submitted an unknown vehicle code |
| 409 | `duplicate_packet_conflict`: this device/timestamp already has different saved data |
| 415 | `unsupported_media_type`: request is not JSON |

There are no session-based alternatives to the device key, including for administrators. Browser cookie authentication cannot grant access to this endpoint. Send hardware traffic directly to the production HTTPS URL; the localhost example below is for testing on the server machine.

## Local smoke test

Create/activate and provision the intended device first. This Python-only example prompts for the credential without placing it in shell history. Its generated current timestamp is appropriate for a connectivity smoke test; real firmware must send the actual GNSS timestamp and measured fix.

```bash
python - <<'PY'
import getpass
import json
from datetime import datetime, timezone
from urllib.request import Request, urlopen

key = getpass.getpass("X-Device-Key: ")
packet = {
    "vehicle_id": "BUS-06", "latitude": 24.7441, "longitude": 90.4093,
    "speed": 32.5, "heading": 148.2, "satellites": 11, "hdop": 0.9,
    "gps_fix": True, "timestamp": datetime.now(timezone.utc).isoformat(),
}
request = Request(
    "http://127.0.0.1:8000/api/v1/vehicles/location/",
    data=json.dumps(packet).encode(), method="POST",
    headers={"Content-Type": "application/json", "X-Device-Key": key},
)
with urlopen(request, timeout=10) as response:
    print(response.status, response.read().decode())
PY
```

The endpoint and authentication scheme are also documented in `/api/schema/` and `/api/docs/`. The passenger home remains an explicitly labeled demo provider; ingesting a real fix does not silently turn those demo arrivals/seats into live data.

## Validation

```bash
python manage.py check
python manage.py makemigrations --check
python manage.py test tests.test_gps_ingestion tests.test_device_key_migration
python manage.py spectacular --validate --fail-on-warn
python manage.py test tests
```

Tests use PostGIS and cover successful persistence, server receipt time, key failures, browser-session rejection, unknown/wrong vehicles, inactive devices/vehicles, invalid coordinates and measurements, fix/timestamp validation, stale/future data, optional quality fields, exact/conflicting/concurrent duplicates, transaction rollback, key rotation, reassignments, schema authentication, and safe backfill of existing device key IDs. WebSocket commit timing, fanout, session authorization, and Redis failures are covered by the additional tests documented in [REALTIME.md](REALTIME.md).
