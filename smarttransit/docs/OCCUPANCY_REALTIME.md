# Live authoritative seat states

`/ws/occupancy/` is a read-only Django Channels stream using the configured Redis channel layer. It shares the application's origin validation and browser session authentication. Active passenger/operator/admin accounts with public-transport access may connect; device keys and anonymous sessions do not authenticate this browser stream. Clients may send `{"type":"ping"}` and receive `{"type":"pong"}`. Domain writes and arbitrary group subscription requests are rejected.

The passenger seat page connects to `/ws/occupancy/?trip_id=<id>`. Django validates public trip visibility and subscribes the connection to a server-selected trip group. The unfiltered URL is also available for public seat-change monitoring. It receives public deltas without a fleet-wide initial dump.

## Payloads

A committed final-state transition broadcasts:

```json
{
  "type": "seat.state",
  "vehicle_id": "BUS-06",
  "trip_id": "1",
  "seat_id": "A1",
  "physical_state": "OCCUPIED",
  "booking_state": "FREE",
  "final_state": "OCCUPIED",
  "confidence": 0.96,
  "revision": 2
}
```

Vehicle and seat identifiers are configured codes; trip IDs are strings. `confidence` is null when the reconciler treats physical state as unknown. The additive `revision` is a monotonically increasing per-trip/seat projection version, allowing the browser to reject delayed older messages. Payloads never contain passenger contact details, booking references, device credentials, imagery or arbitrary inference payloads.

A scoped connection receives `seat.snapshot` after joining its group and periodically thereafter:

```json
{
  "type": "seat.snapshot",
  "trip_id": "1",
  "vehicle_id": "BUS-06",
  "selection_enabled": true,
  "seats": [
    {
      "type": "seat.state",
      "vehicle_id": "BUS-06",
      "trip_id": "1",
      "seat_id": "A1",
      "physical_state": "UNKNOWN",
      "booking_state": "FREE",
      "final_state": "AVAILABLE",
      "confidence": null,
      "revision": 1,
      "fare": "65.50"
    }
  ]
}
```

The snapshot includes Django's trip-selection decision and current fare. It repairs changes missed while disconnected or during a temporary broker failure. No physical/booking/confidence rule is reimplemented in the browser.

## Sources and commit behavior

`TripSeatState` stores a versioned projection, not a replacement for bookings, inference metadata, manual blocks or the reconciliation engine. Refresh locks the trip, reads the authoritative seat service in one annotated query, compares the projection and bulk-writes differences. A stable layout needs three domain reads plus transaction control, independent of seat count. Physical/booking/confidence metadata changes advance the revision; broadcasts occur only when final state changes. Newly discovered normal available seats seed a quiet baseline; unavailable initial states are announced.

All refresh notifications are scheduled with `transaction.on_commit()`. They see committed source records, and refresh publication also waits for its own commit. Rollbacks emit nothing. Multiple callbacks for the same transaction converge on its committed final result without duplicate final-state events.

Sources include:

- Raspberry Pi batch ingestion (explicit hook, since `bulk_create` bypasses model signals).
- Booking creation, status changes and deletion through model save/delete paths.
- Manual seat changes, including block/unblock.
- Trip, vehicle, route and device changes that affect the public projection.
- Server-side periodic refresh while clients are connected, including inference becoming stale.

`OCCUPANCY_WS_REFRESH_SECONDS` defaults to 15. Scoped clients receive periodic full snapshots; unfiltered monitors trigger periodic refresh of current public trips and receive resulting deltas. Direct `QuerySet.update()`/`bulk_update()` writers bypass Django signals: trusted bulk writers should call `schedule_vehicle_reconciliation(vehicle_id)` in their transaction for immediate publication. Otherwise connected clients recover those writes at the next server refresh. An inactive/deleted/nonpublic trip closes a scoped connection with 4404.

Redis publication uses bounded retries and is best-effort; a broker outage never reverses a successful database booking or inference write. This is not a durable event log. Trip snapshots provide recovery, and booking submission always revalidates under database locks.

## Passenger behavior

`static/js/seats.js` uses only the server's `final_state` to render availability. Local `SELECTED` is kept separately from authoritative state. A selected seat becoming `RESERVED`, `OCCUPIED` or `BLOCKED` clears the selection, fare and Continue Booking control, then announces exactly:

> This seat is no longer available. Please choose another seat.

The page ignores other trips/vehicles, unknown seats, malformed messages and older revisions. Reconnection uses backoff and a new authoritative snapshot. Ping/pong detects an unhealthy connection. Page teardown closes the socket and stops timers. The same layout and checkout flow remain usable; final booking checks continue to protect against races even when a stream is temporarily unavailable.

## Run and validate

Apply migrations and run the existing ASGI application with Redis configured:

```bash
python manage.py migrate
# From the smarttransit directory:
daphne -b 127.0.0.1 -p 8000 config.asgi:application
```

```bash
python manage.py test tests.test_occupancy_realtime tests.test_occupancy_websocket
python tests/browser/occupancy_stream.py
```

Tests cover commit/rollback, final-state comparison, inference/booking/manual-block hooks, stale observations, revision advancement, bounded queries, broker failure, session/origin restrictions, trip isolation, recovery snapshots, timer cleanup and real ASGI booking fanout. Chrome checks cover all three unavailable states, the exact conflict message, server authority, old revisions, reconnect recovery and mobile/desktop rendering.
