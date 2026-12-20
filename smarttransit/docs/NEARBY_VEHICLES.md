# Nearby vehicle search

`GET /api/v1/vehicles/nearby/` requires an active Django browser session with `VIEW_PUBLIC_TRANSPORT`. Hardware keys do not authenticate passenger queries. Anonymous/forbidden API requests receive HTTP 403; invalid parameters receive HTTP 400. Responses disable caching.

Example (send the logged-in browser session cookie):

```text
/api/v1/vehicles/nearby/?latitude=24.75&longitude=90.40&radius_km=5
```

| Parameter | Contract |
| --- | --- |
| `latitude` | Required finite number, -90 through 90 |
| `longitude` | Required finite number, -180 through 180 |
| `radius_km` | 0.1 through 50 km; defaults to 5 |
| `route_id` | Optional positive Route primary key; filters the current in-progress trip's route |
| `q` | Optional destination/origin/route-name/vehicle-code search, maximum 100 characters |

`route_id` refers to the current assignment, not any past trip. With overlapping in-progress trips, the most recently departed trip wins, matching live-map metadata. Cancelled, completed, scheduled, future-departure, and inactive-route trips do not establish a current route. Vehicles without an assigned route are still discoverable when no route filter is requested. A valid but unknown route ID returns an empty list.

Response shape (illustrative only):

```json
{
  "results": [{
    "vehicle_id": "BUS-06",
    "route": {"id": 1, "name": "Campus service", "origin": "JKKNIU", "destination": "Mymensingh"},
    "latitude": 24.751,
    "longitude": 90.40,
    "distance_km": 0.111,
    "speed": 32.5,
    "heading": 148.2,
    "available_seats": null,
    "last_update": "2026-12-20T06:30:00Z",
    "status": "live"
  }],
  "count": 1,
  "limit": 100,
  "truncated": false,
  "server_time": "2026-12-20T06:30:03Z",
  "stale_after_seconds": 120
}
```

`last_update` is GNSS capture time, not upload time. Speed is km/h; heading is degrees clockwise from north. `status: live` indicates fresh usable GPS, not an arrival prediction or vehicle workflow state. `route` may be null. Seats remain null until authoritative occupancy exists; capacity is not inferred as seat availability. Distances are straight-line kilometers rounded to three decimals, not road distances or ETAs. Sorting uses unrounded database distances.

## Spatial query and freshness

`apps/vehicles/nearby.py` builds one bounded candidate query against `VehicleLocation.location`, the existing WGS84 geography PointField:

1. PostGIS `ST_DWithin` filters within the radius, using an index-eligible spatial predicate on the existing GiST index. There is no application-side bounding-box or Haversine calculation.
2. A correlated subquery uses the vehicle-leading latest-GPS index to select the newest capture, receipt, and UUID. A historical nearby sample cannot represent a vehicle whose latest position has moved out of range. A newer no-fix sample also prevents an older valid position from being shown.
3. Samples must have a fix and capture age strictly less than `GPS_STALE_AFTER_SECONDS`. Future receipt times and captures beyond `GPS_FUTURE_TOLERANCE_SECONDS` are excluded. Inactive and retired vehicles are excluded.
4. PostGIS `ST_Distance` on geography computes spheroidal distances; SQL orders nearest first, with stable vehicle-code/UUID tie breakers, and limits materialization to 101 rows. The extra row only detects truncation. At most 100 results are returned.
5. Route metadata is loaded in one bounded bulk query for the returned rows. No full fleet or full GPS history is loaded into Python.

The spatial and latest-position indexes already exist; no migration is needed. Database planners may choose a sequential scan for tiny tables; the query remains spatial and index-eligible. Verify production plans and workload sizes with `EXPLAIN` before making capacity claims. References: [GeoDjango spatial lookups](https://docs.djangoproject.com/en/5.2/ref/contrib/gis/geoquerysets/#dwithin), [PostGIS ST_DWithin](https://postgis.net/docs/ST_DWithin.html).

## Passenger home and privacy

Home at `/app/` starts with **Location required**, without bus demos or inferred coordinates. Only tapping **Use my location** calls browser geolocation. Denied permissions show instructions for enabling access; unavailable GPS and timeouts show retry guidance. JavaScript and HTTPS (or localhost) are required. No IP geolocation or map-center fallback is used.

After permission, the browser sends actual coordinates to this endpoint with the selected radius and optional search text. Coordinates stay in page memory for at most a minute and are not placed in page-history URLs, cookies, or local storage. The endpoint does not store passenger positions. GET request query strings can appear in infrastructure access logs; configure those logs appropriately for location data.

Cards refresh at most every 30 seconds, or before their earliest GPS freshness deadline. Changing radius or search cancels superseded requests. Each response is checked against the active request so late responses cannot replace newer results. After the location expires, the user must refresh it. Page exit cancels requests and clears local coordinates. Errors, loading, empty results, expired sessions, and denied location all have explicit UI states.

## Verification

```bash
python manage.py check
python manage.py test tests.test_nearby_vehicles tests.test_passenger_home
SMARTTRANSIT_TEST_REDIS=1 python manage.py test tests
python manage.py spectacular --validate --fail-on-warn --file /tmp/smarttransit-schema.yml
```

Tests use real PostGIS for spatial filtering/distance ordering, latest-sample correctness, freshness boundaries, current-route filtering, limits, and validation. They also inspect generated SQL for `ST_DWithin`, `ST_Distance`, ordering, and the database limit.

Optional Python Playwright/Chrome check: `python tests/browser/nearby_home.py`. It serves the real template with fixture API responses and verifies zero API requests before consent or after denial, actual granted coordinates, safe rendering, mobile/desktop sizing, search, empty/error/retry states, and expired-session handling. Fixtures do not write application data.
