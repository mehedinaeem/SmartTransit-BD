# Real-time vehicle locations

## Runtime and access

`/ws/vehicles/` is a read-only Django Channels stream backed by Redis. Run PostgreSQL/PostGIS and Redis as described in [DATABASE.md](DATABASE.md), then start the ASGI application:

```bash
python manage.py runserver
# Or use Daphne directly:
daphne -b 127.0.0.1 -p 8000 config.asgi:application
```

The installed Daphne app supplies the development ASGI server. WSGI servers cannot serve this socket. Production proxies must forward WebSocket upgrades and use HTTPS/WSS.

The existing `CHANNEL_REDIS_URL` setting (defaulting to `REDIS_URL`) configures `channels_redis.core.RedisChannelLayer`. There is no runtime in-memory fallback. `VEHICLE_WS_REDIS_TIMEOUT_SECONDS=2` bounds each broker operation; `VEHICLE_WS_MAX_MESSAGE_BYTES=4096` bounds incoming application messages. Configure secrets and connection URLs through the environment.

ASGI wraps the router with `AllowedHostsOriginValidator` and `AuthMiddlewareStack`. Connect from an allowed origin using an existing Django login session. Active passengers, operators, and admins with the public transport capability may subscribe. Anonymous clients are rejected with code 4401; unauthorized/inactive users with 4403. Browsers may expose a generic handshake failure for rejections before acceptance. Device keys authenticate the HTTP ingestion endpoint only.

Authorization occurs at connection time. Logout or role changes do not automatically revoke an established socket; browser code should close it on logout. Future restricted fleet streams will require separate scope checks and revocation behavior.

## Event contract

After a new GPS sample commits, the ingestion service schedules a publisher through `transaction.on_commit`. The publisher sends to the internal `vehicles.locations` group. Consumers forward this payload:

```json
{
  "type": "vehicle.location",
  "vehicle_id": "BUS-06",
  "latitude": 24.7441,
  "longitude": 90.4093,
  "speed": 32.5,
  "heading": 148.2,
  "satellites": 11,
  "hdop": 0.9,
  "gps_fix": true,
  "timestamp": "2026-12-19T12:30:00Z",
  "received_at": "2026-12-19T12:30:01Z"
}
```

`timestamp` is GNSS capture time; `received_at` is Django receipt time. Speed is km/h. Optional `satellites` and `hdop` may be null. Coordinates come from the persisted WGS84 PointField. Exact HTTP retries, rejected packets, and rolled-back transactions publish nothing. No database migration is required for broadcasting.

## Client protocol and failures

The only supported client command is exactly `{"type":"ping"}`; the response is `{"type":"pong"}`. A ping refreshes Redis group membership and detects broker trouble. Send one approximately every 30 seconds. Client publishing and arbitrary subscriptions are unsupported. Invalid JSON, non-object JSON, non-finite JSON values, binary messages, and unsupported commands receive a structured error without terminating a healthy connection. Oversized messages close with 1009.

Broker failures during connection, heartbeat, or channel reads close with 1013. Clients should reconnect with capped exponential backoff and jitter. Disconnect removes group membership; cleanup failure is logged and Redis expiry eventually removes the entry. Publication retries once after 50 ms, with each attempt bounded by the configured timeout. Exhausted attempts are logged without credentials or location payloads. The committed GPS HTTP response remains successful even when Redis is unavailable.

Delivery is best effort, with no durable outbox, replay, or initial snapshot. Events may be missed during outages or disconnects; retrying an uncertain send can also produce duplicates. Accepted late samples can arrive after newer GNSS samples. Clients should deduplicate per vehicle, compare GNSS timestamps, and avoid moving a marker backward to an older sample. Database history remains authoritative. The [passenger tracking page](LIVE_TRACKING.md) repairs missed updates with authenticated `/app/live/snapshot/` reads after reconnect and once per minute. The socket itself does not replay events.

Minimal same-origin browser connection (the session cookie is sent automatically):

```javascript
const scheme = location.protocol === "https:" ? "wss" : "ws";
const socket = new WebSocket(`${scheme}://${location.host}/ws/vehicles/`);
let heartbeat;
socket.onopen = () => {
  heartbeat = setInterval(() => {
    if (socket.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify({type: "ping"}));
    }
  }, 30000);
};
socket.onmessage = ({data}) => {
  const event = JSON.parse(data);
  if (event.type === "vehicle.location") console.log(event);
};
socket.onclose = () => clearInterval(heartbeat);
```

The [passenger tracking page](LIVE_TRACKING.md) at `/app/live/` uses this stream with real database snapshots. Passenger home now uses the [PostGIS nearby API](NEARBY_VEHICLES.md) after browser geolocation permission.

## Verification

Normal tests isolate channel traffic with an in-memory layer. The opt-in Redis integration suite uses a unique test namespace, without flushing production keys:

```bash
python manage.py test tests.test_vehicle_websocket tests.test_vehicle_broadcasting
SMARTTRANSIT_TEST_REDIS=1 python manage.py test tests
```

PostGIS must be running for database tests; the opt-in command also needs configured Redis. Tests cover authentication and origins, fanout to multiple clients, disconnect cleanup, malformed messages, read-only behavior, bounded broker failures, commit/rollback timing, duplicate suppression, and real HTTP ingestion through the complete ASGI session stack.
