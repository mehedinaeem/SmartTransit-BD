# Occupancy ingestion and authoritative seat reconciliation

Current real project status:

- **Computer Vision: Training and Testing**
- **Raspberry Pi: Integration in Progress**

This implements the Django integration contract and reconciliation logic. It does not train/deploy a vision model or claim that field hardware is already integrated. No observations or occupied seats are seeded.

## Raspberry Pi API

`POST /api/v1/occupancy/` accepts JSON inference metadata only:

```json
{
  "vehicle_id": "BUS-06",
  "timestamp": "2026-12-20T10:00:00+06:00",
  "model_version": "seat-yolo-v0.1",
  "seats": [
    {"seat_id": "A1", "physical_state": "OCCUPIED", "confidence": 0.96},
    {"seat_id": "A2", "physical_state": "EMPTY", "confidence": 0.92}
  ]
}
```

`vehicle_id` is the configured vehicle code; each `seat_id` is its seat code, not a database primary key. Physical states are `EMPTY`, `OCCUPIED`, `UNKNOWN`. Confidence is a finite decimal between 0 and 1, inclusive (up to five decimal places). Model version is required and at most 100 characters. A packet contains 1–200 distinct configured seats; duplicate codes are rejected case-insensitively.

Authenticate with `X-Device-Key: <key_id UUID>.<provisioned secret>`, using the existing hashed-key provisioning mechanism. Only active `RASPBERRY_PI` devices assigned to the requested active/non-retired vehicle are permitted. Browser sessions and GPS tracker credentials cannot submit occupancy. The service rechecks active status, type, assignment and credential version under locks, protecting against a revoked/rotated key between authentication and persistence.

Capture timestamps must include `Z` or an explicit UTC offset. Defaults:

- `OCCUPANCY_MAX_PACKET_AGE_SECONDS=300`: maximum new packet age.
- `OCCUPANCY_FUTURE_TOLERANCE_SECONDS=30`: permitted hardware clock lead.
- `OCCUPANCY_STALE_AFTER_SECONDS=60`: physical-state freshness window.
- `OCCUPANCY_MIN_CONFIDENCE=0.70` in Django settings: minimum confidence used by reconciliation.

The server records receipt time independently and advances `Device.last_seen` monotonically. One `OccupancyEvent` per seat stores vehicle, device, seat, capture/receipt timestamps, model version, physical state and confidence. No raw images, video, embeddings, passenger identities, file paths or arbitrary payload field is persisted. Unexpected top-level/nested fields, including media fields, are rejected rather than saved. No media upload parser or storage path is provided.

Packets are atomic. Lock order is vehicle, device, then seat rows in primary-key order. Validation failure creates no partial events or last-seen update. Exact inference retries return 200 with `duplicate: true`; first ingestion returns 201 with `events_created`. A device/seat/capture-time uniqueness constraint prevents duplicate samples. Changed metadata for an already recorded sample returns 409. Invalid packets return 400, invalid/missing credentials 401, and invalid device scope/type/vehicle status 403. Successful responses expose no device credentials.

The read-only Django admin lists inference metadata for inspection; it does not provide manual event editing.

## Authoritative engine

`apps/occupancy/services/seat_reconciliation.py` defines the pure `reconcile_seat_state(blocked=..., physical_state=..., booking_state=...)` policy. Inputs are validated; unknown vocabulary raises a clear error.

| Physical | Booking | Final (unblocked) |
| --- | --- | --- |
| EMPTY | FREE | AVAILABLE |
| EMPTY | RESERVED | RESERVED |
| OCCUPIED | FREE | OCCUPIED |
| OCCUPIED | RESERVED | OCCUPIED |
| UNKNOWN | RESERVED | RESERVED |
| UNKNOWN | FREE | AVAILABLE (prototype booking-only fallback) |

A manual block overrides every combination and returns `BLOCKED`. `UNKNOWN + FREE` keeps the booking-only fallback needed while vision/Pi integration is unfinished. It does not assert that the physical seat is empty. An unknown, stale or low-confidence observation never clears an active reservation.

`get_trip_seat_states(trip)` uses the latest capture per seat, ordered by capture time, receipt time and ID. It considers active assigned Pi sources and ignores impossible future receipts/captures. The newest low-confidence observation becomes `UNKNOWN`; the reader does not revive an older high-confidence sample. Stale/missing observations also become `UNKNOWN`. Active booking states (`PENDING`, `CONFIRMED`) map to `RESERVED`; other bookings map to `FREE`.

The seat-state service uses one annotated ORM query regardless of layout size, including active-booking checks and indexed observation lookups. The passenger page and API expose the reconciled state. Booking creation checks the current physical state while the seat/vehicle locks are held and returns the existing `SEAT_NOT_AVAILABLE` 409 for a confident occupied seat. Ingestion takes compatible locks, so booking and inference writes cannot interleave within that critical section. Later occupancy can override the visual final state without cancelling or erasing the reservation.

## Validation

```bash
python manage.py migrate
python manage.py test tests.test_occupancy_ingestion tests.test_seat_reconciliation
```

Tests cover all manual/physical/booking combinations, booking integration, freshness/confidence, out-of-order samples, bounded queries, hardware authentication, assignment, key rotation, payload validation, media rejection, atomicity, retries and simultaneous duplicate requests.

## Live updates

The [Channels seat stream](OCCUPANCY_REALTIME.md) publishes committed final-state changes from inference, booking and manual seat changes. The passenger page uses trip-scoped snapshots and server revisions, with all reconciliation remaining in Django.
