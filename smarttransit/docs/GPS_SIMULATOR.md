# GPS device simulator — DEVELOPMENT / DEMO ONLY

`scripts/gps_device_simulator.py` simulates the JSON telemetry sender in an ESP32 + A7670E + GNSS tracker. It uses the Python standard library, with no Django imports or extra packages. It does not emulate the modem's AT commands or actual satellite positioning.

**Use only a development server, a dedicated demo vehicle, and a dedicated demo GPS device.** Accepted packets are real database writes and real WebSocket broadcasts. Synthetic coordinates are not marked separately in the current storage model. Never run it with a production vehicle/device credential or alongside the real tracker for that vehicle.

## Prepare Django

From the `smarttransit/` directory, activate the project environment, start PostgreSQL/PostGIS and Redis, apply migrations, and run Django:

```bash
source .venv/bin/activate
python manage.py migrate
python manage.py runserver
```

See [DATABASE.md](DATABASE.md) for infrastructure startup. In Django Admin, create an active demo Vehicle (for example `BUS-DEMO`) and an active associated Device of type `GPS_TRACKER` (for example device identifier `SIMULATOR-DEMO`). The script does not create or modify these records for you.

In another terminal, provision that demo device's credential:

```bash
python manage.py rotate_device_key SIMULATOR-DEMO
```

Copy the **whole** printed `<public-key-UUID>.<secret>` value. The device must belong to the vehicle named by `GPS_VEHICLE_ID`. See [GPS_INGESTION.md](GPS_INGESTION.md) for authentication and validation.

## Configure and run

The three variables are required. `GPS_API_URL` is the complete endpoint URL, including the trailing slash:

```bash
cd smarttransit  # If currently at the repository root.
export GPS_API_URL='http://127.0.0.1:8000/api/v1/vehicles/location/'
export GPS_VEHICLE_ID='BUS-DEMO'
# Bash: paste the full provisioned credential at the hidden prompt.
read -rsp 'Demo device key: ' GPS_DEVICE_KEY; printf '\n'
export GPS_DEVICE_KEY
python3 scripts/gps_device_simulator.py
```

The script reads process environment variables, not Django's `.env` file. Do not commit credentials or place them in URLs. HTTP is appropriate for localhost development; use HTTPS with a valid certificate for a remote development server. TLS verification stays enabled. Redirects are refused so credentials are never forwarded to another endpoint.

Example output (coordinates and response vary):

```text
DEVELOPMENT/DEMO ONLY — synthetic GPS; Ctrl+C to stop.
BUS-DEMO | 24.57966, 90.39435 | 29.0 km/h
HTTP 201: "{...}"
```

Press **Ctrl+C** to stop cleanly, including during a request or sleep. Afterwards:

```bash
unset GPS_DEVICE_KEY
```

## Simulation behavior

- A synthetic coordinate sequence near Trishal, Bangladesh, travels north then returns along the same sequence. It slows and stops at the ends, with no jump from the final point to the start. This is illustrative geometry, not surveyed road navigation or a verified scheduled route.
- Packets start immediately and then approximately every three seconds. Monotonic pacing accounts for request duration and avoids catch-up bursts. Slow requests can extend the interval; each request has a ten-second timeout.
- Each packet supplies `vehicle_id`, `latitude`, `longitude`, `speed` (km/h), `heading` (degrees clockwise from north), `satellites`, `hdop`, `gps_fix: true`, and a new microsecond-precision UTC `timestamp`.
- Speed and heading follow the synthetic itinerary; satellite count (9–13) and HDOP (0.7–1.2) vary. Timestamps always use the current system clock, so keep the simulator and server clocks synchronized.
- The script prints the vehicle, coordinates, speed, HTTP status, and a bounded response body. It never intentionally prints the key; matching keys in response bodies are redacted and terminal control characters are escaped.
- Network failures and timeouts are reported without a traceback. The next iteration sends a fresh sample. An uncertain upload is not retried: this tool tests continuous telemetry rather than device buffering/replay.
- HTTP validation errors and server errors are printed, then sampling continues. HTTP 401/403/404 stop the simulator so you can fix authentication, activation, or vehicle assignment. Redirect responses also stop it. Exit codes: 0 for Ctrl+C, 1 for those terminal HTTP failures, 2 for configuration errors.

## Watch the map

Sign in to Django and open `/app/live/`, then choose the demo vehicle. Successful new packets broadcast through `/ws/vehicles/`; markers move and heading updates. An active trip with a route and ordered stops is required to display route metadata. The simulator sends GPS only; it does not fabricate seat occupancy or next-stop progress.

Stopping the script leaves the last saved position visible. It becomes `GPS stale` after the configured `GPS_STALE_AFTER_SECONDS` (120 seconds by default). Redis must be running for broadcasts. A successful HTTP response proves ingestion, not guaranteed WebSocket delivery; see [REALTIME.md](REALTIME.md).

Common problems:

| Response | Check |
| --- | --- |
| Connection unavailable | Django is running; correct host/port; remote TLS certificate is valid |
| 301/302/307/308 | Use the final URL with its trailing slash; check HTTPS redirects |
| 401/403 | Full device credential, device activation/type, and vehicle assignment |
| 404 | Vehicle code exists and the endpoint URL is correct |
| 400 | Printed validation details; system clock and GPS freshness policy |
| 409 | Another sender is using the same device and capture timestamp |
| 5xx | Django logs and PostgreSQL availability |

## Tests

```bash
python manage.py test tests.test_gps_device_simulator
```

Tests use mocked HTTP and clocks; they do not send synthetic telemetry to the application database. They verify the actual ingestion serializer contract, return-route sequence, headers, timeouts, pacing, errors, credential redaction, redirect refusal, and Ctrl+C behavior.
