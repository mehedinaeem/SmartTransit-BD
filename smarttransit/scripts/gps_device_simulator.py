#!/usr/bin/env python3
"""DEVELOPMENT/DEMO ONLY: send synthetic ESP32/A7670E-style GNSS packets.

Uses the Python standard library. Does not register devices or bypass authentication.
"""
import itertools
import json
import os
import random
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

INTERVAL_SECONDS = 3.0
HTTP_TIMEOUT_SECONDS = 10
MAX_RESPONSE_BYTES = 4096
API_PATH = '/api/v1/vehicles/location/'


@dataclass(frozen=True)
class RoutePoint:
    latitude: float
    longitude: float
    speed: float
    heading: float


# Synthetic northbound corridor near Trishal, Bangladesh, then the same way back.
# Roughly 5–25 m between points: illustrative, not surveyed navigation geometry.
# Slower departure/arrival and a stop at each end avoid a teleporting loop.
ROUTE = (
    RoutePoint(24.57920, 90.39420, 0.0, 16.0),
    RoutePoint(24.57929, 90.39423, 12.0, 16.0),
    RoutePoint(24.57945, 90.39428, 22.0, 16.0),
    RoutePoint(24.57966, 90.39435, 29.0, 17.0),
    RoutePoint(24.57988, 90.39442, 30.0, 16.0),
    RoutePoint(24.58010, 90.39449, 30.0, 16.0),
    RoutePoint(24.58032, 90.39456, 30.0, 16.0),
    RoutePoint(24.58053, 90.39464, 29.0, 19.0),
    RoutePoint(24.58074, 90.39472, 29.0, 19.0),
    RoutePoint(24.58095, 90.39481, 30.0, 21.0),
    RoutePoint(24.58116, 90.39490, 30.0, 21.0),
    RoutePoint(24.58137, 90.39499, 30.0, 21.0),
    RoutePoint(24.58158, 90.39507, 29.0, 19.0),
    RoutePoint(24.58179, 90.39515, 29.0, 19.0),
    RoutePoint(24.58200, 90.39522, 29.0, 17.0),
    RoutePoint(24.58221, 90.39529, 29.0, 17.0),
    RoutePoint(24.58242, 90.39536, 29.0, 17.0),
    RoutePoint(24.58258, 90.39541, 22.0, 16.0),
    RoutePoint(24.58267, 90.39544, 12.0, 16.0),
    RoutePoint(24.58271, 90.39545, 0.0, 16.0),
)


class ConfigurationError(ValueError):
    pass


@dataclass(frozen=True)
class Configuration:
    api_url: str
    device_key: str
    vehicle_id: str

    @classmethod
    def from_environment(cls, environ=None):
        environ = os.environ if environ is None else environ
        values = {name: environ.get(name, '').strip()
                  for name in ('GPS_API_URL', 'GPS_DEVICE_KEY', 'GPS_VEHICLE_ID')}
        missing = [name for name, value in values.items() if not value]
        if missing:
            raise ConfigurationError('Set required environment variables: ' + ', '.join(missing))
        try:
            url = urlsplit(values['GPS_API_URL'])
            valid = (url.scheme in ('http', 'https') and url.hostname and url.port != 0
                     and not url.username and not url.password and not url.query and not url.fragment
                     and url.path == API_PATH)
        except ValueError:
            valid = False
        if not valid or any(char.isspace() for char in values['GPS_API_URL']):
            raise ConfigurationError('GPS_API_URL must be an HTTP(S) URL ending in ' + API_PATH + ' with no credentials, query, or fragment.')
        if any(ord(char) < 33 or ord(char) > 126 for char in values['GPS_DEVICE_KEY']):
            raise ConfigurationError('GPS_DEVICE_KEY must contain printable ASCII without whitespace.')
        if len(values['GPS_VEHICLE_ID']) > 32 or any(ord(char) < 32 for char in values['GPS_VEHICLE_ID']):
            raise ConfigurationError('GPS_VEHICLE_ID must be a vehicle code of at most 32 characters.')
        return cls(values['GPS_API_URL'], values['GPS_DEVICE_KEY'], values['GPS_VEHICLE_ID'])


class NoRedirects(HTTPRedirectHandler):
    """Never forward the device credential to a redirect destination."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def route_points():
    reverse = tuple(RoutePoint(p.latitude, p.longitude, p.speed, (p.heading + 180) % 360)
                    for p in reversed(ROUTE[1:-1]))
    return itertools.cycle(ROUTE + reverse)


def make_packet(vehicle_id, point):
    return {
        'vehicle_id': vehicle_id,
        'latitude': point.latitude, 'longitude': point.longitude,
        'speed': point.speed, 'heading': point.heading,
        'satellites': random.randint(9, 13), 'hdop': round(random.uniform(0.7, 1.2), 2),
        'gps_fix': True,
        'timestamp': datetime.now(timezone.utc).isoformat(timespec='microseconds').replace('+00:00', 'Z'),
    }


def post_packet(opener, configuration, packet):
    request = Request(configuration.api_url, data=json.dumps(packet).encode('utf-8'), method='POST', headers={
        'Content-Type': 'application/json', 'Accept': 'application/json',
        'X-Device-Key': configuration.device_key,
        'User-Agent': 'SmartTransit-BD-GPS-Simulator/1.0 (development-only)',
    })
    try:
        response = opener.open(request, timeout=HTTP_TIMEOUT_SECONDS)
    except HTTPError as error:
        response = error  # Keep status and validation errors visible without a traceback.
    with response:
        body = response.read(MAX_RESPONSE_BYTES + 1)
        truncated = len(body) > MAX_RESPONSE_BYTES
        message = body[:MAX_RESPONSE_BYTES].decode('utf-8', errors='replace')
        # A misconfigured proxy may echo request headers; never print the credential.
        message = message.replace(configuration.device_key, '[REDACTED]')
        # JSON encoding escapes terminal control characters and multiline HTML errors.
        return response.code, json.dumps(message, ensure_ascii=True) + (' [truncated]' if truncated else '')


def run(configuration):
    opener = build_opener(NoRedirects())
    print('DEVELOPMENT/DEMO ONLY — synthetic GPS; Ctrl+C to stop.', flush=True)
    print('Uses real ingestion/storage/broadcasting. Use a dedicated demo vehicle and device.', flush=True)
    for point in route_points():
        started = time.monotonic()
        packet = make_packet(configuration.vehicle_id, point)
        print(f"{configuration.vehicle_id} | {point.latitude:.5f}, {point.longitude:.5f} | {point.speed:.1f} km/h", flush=True)
        try:
            status, body = post_packet(opener, configuration, packet)
            print(f'HTTP {status}: {body}', flush=True)
            if status in (401, 403, 404):
                print('Stopped: check device credentials, activation, and vehicle assignment.', flush=True)
                return 1
            if 300 <= status < 400:
                print('Stopped: redirects are disabled; configure the final ingestion URL.', flush=True)
                return 1
        except (URLError, OSError, TimeoutError):
            print('HTTP unavailable (network/TLS/timeout). Trying the next fresh sample in about 3 seconds.', flush=True)
        # Monotonic pacing includes request duration; never burst to catch up.
        time.sleep(max(0.1, INTERVAL_SECONDS - (time.monotonic() - started)))
    return 0


def main():
    try:
        return run(Configuration.from_environment())
    except ConfigurationError as error:
        print(f'Configuration error: {error}', file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print('\nGPS simulator stopped cleanly.', flush=True)
        return 0


if __name__ == '__main__':
    raise SystemExit(main())
