# Passenger live tracking

`/app/live/` is a session-protected Django Template page using locally hosted Leaflet 1.9.4, vanilla JavaScript, OpenStreetMap tiles, and the existing `/ws/vehicles/` stream. Home's Live Tracking action and the passenger Live navigation link open it. No Node/npm build or frontend framework is needed.

## Data and display

`apps/dashboard/tracking.py` supplies the initial snapshot and `/app/live/snapshot/` supplies authenticated, read-only JSON for resynchronization. Both responses disable caching. The service loads active, non-retired vehicles, their latest valid-fix GNSS sample, and their most recently departed in-progress trip on an active route. The latest sample is ordered by GNSS time, receipt time, and UUID, using the existing composite index. Samples with future receipt times or capture times beyond the configured GPS clock tolerance are excluded. Batched queries avoid one database query per vehicle.

Configure vehicles, routes, ordered spatial stops, and an `IN_PROGRESS` trip in Django Admin. Supply device-authenticated GPS through the [ingestion endpoint](GPS_INGESTION.md). The map and passenger Home both use real database telemetry; Home requires actual browser coordinates for nearby search. Vehicles without GPS remain selectable; inactive/retired vehicles are excluded. Routes and destinations come from the active trip. Select a bus marker or choose it in the bus list to display its route and stops.

The current schema has stop points but no road geometry, so a dashed schematic connects ordered stops. It is explicitly labelled and does not claim road directions. Available Seats and Next Stop display `Unavailable`: neither authoritative occupancy nor trip-stop progress exists yet. Capacity is not treated as free seats. Those fields are prepared in the service response for later integration.

The map shows speed, destination, GNSS age, and independent GPS freshness. Old positions are retained with dimmed markers and a `GPS stale` label; stale speed is hidden. The freshness threshold uses `GPS_STALE_AFTER_SECONDS`, shared with the backend. An open WebSocket alone does not mean the GPS is live.

## Browser behavior

- Newer events update the matching marker with one-second visual interpolation. A new event interrupts from the current displayed point. Heading takes the shortest rotation arc on an inner icon, preserving Leaflet's positioning transform. Reduced-motion preference disables interpolation. Stale-to-new and initial snapshots use immediate placement.
- Duplicate and older capture timestamps cannot replace newer positions. Receipt time breaks equal capture-time ties. Coordinates and event fields are checked before use. Untrusted vehicle/route/stop text uses `textContent` or Django's escaped `json_script`.
- Connection states cover connecting, connected, disconnected, and reconnecting. Reconnection uses capped exponential backoff with jitter. Ping/pong detects stalled connections. Authorization failures stop reconnection and ask the user to sign in again.
- After each connection and once per minute, a fresh snapshot repairs missed updates and refreshes route metadata. Unknown vehicles trigger a snapshot rather than trusting unverified event metadata. Failed snapshots show a recovery notice while stream processing continues.
- My location requests browser geolocation only when tapped. The position and accuracy circle remain in browser memory and are never uploaded to Django. HTTPS or localhost is needed for browser location access. Denied permissions and unavailable GPS have explicit messages.
- Follow bus keeps the selected fresh bus centered. Dragging the map disables follow. My location, Show buses, zoom controls, bus selection, and follow work on mobile and desktop. Timers, geolocation watches, animation frames, and sockets are cleaned up on page exit.

The initial view defaults to the Mymensingh area when no GPS exists. Browser tests use fixture positions; no demo records are inserted into the application database.

## Map provider

The default tile URL is `https://tile.openstreetmap.org/{z}/{x}/{y}.png`, with visible OpenStreetMap copyright attribution. Browser requests use normal HTTP caching. No offline tile downloading or prefetch is implemented. Change `MAP_TILE_URL` and `MAP_TILE_ATTRIBUTION` together for another licensed provider. Follow the [OpenStreetMap tile policy](https://operations.osmfoundation.org/policies/tiles/) and provision a suitable provider for production traffic. Leaflet API reference: [1.9.4](https://leafletjs.com/reference-1.9.4.html).

## Checks

```bash
python manage.py check
SMARTTRANSIT_TEST_REDIS=1 python manage.py test tests
```

`tests/test_live_tracking.py` verifies authentication, snapshots, capture ordering, bounded database queries, exclusion rules, empty data, and safe JSON embedding. The existing stream integration tests verify real session/Redis fanout.

Optional browser smoke test (Python Playwright and an installed Google Chrome are required only for this check):

```bash
python tests/browser/live_tracking.py
```

The browser test serves the real Django template and local static assets with isolated fixture snapshots, simulated WebSocket traffic, and placeholder tiles. It checks mobile/desktop overflow, markers, route stops, interpolation, heading, old-event rejection, malformed frames, stale GPS, follow, geolocation, and reconnection. It writes screenshots to `/tmp/smarttransit-live-mobile.png` and `/tmp/smarttransit-live-desktop.png`. It neither contacts the hardware nor writes application database records.
