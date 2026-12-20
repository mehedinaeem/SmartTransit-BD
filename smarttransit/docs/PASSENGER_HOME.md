# Passenger home

`GET /app/` (`dashboard:passenger-home`) renders Django Templates for active session-authenticated passengers, operators, and admins. Anonymous users are redirected to login. The page greets the current user and provides destination search, quick actions, real nearby bus results, and Home/Routes/Live/Tickets/Profile navigation.

Home no longer has a demo bus provider. Its initial state is **Location required**. Tapping **Use my location** requests browser permission, then queries the [PostGIS nearby endpoint](NEARBY_VEHICLES.md) with actual coordinates. Denied permission, unavailable location, loading, no nearby buses, no search matches, API errors, and expired sessions have explicit states. No coordinates are invented or inferred.

`static/js/nearby.js` uses vanilla JavaScript and session-authenticated fetch. It supports radius selection, debounced destination search, request cancellation, bounded response refresh, and memory-only coordinates. Search text is bounded to 100 characters. Coordinates expire after one minute and must be refreshed. The initial server render ignores coordinate query parameters and does not query the fleet. A JavaScript-disabled browser receives an explanation rather than sample results.

Cards show vehicle code, current route, database distance, speed, GPS update time, and a live-map link. Seat counts display unavailable until occupancy is connected. ETAs and approaching status are not fabricated. Displayed route/vehicle text is inserted safely with `textContent`. Precise coordinates are sent to Django for the search; the endpoint does not save passenger positions. See the nearby endpoint documentation for logging/privacy details.

Live Tracking links to `/app/live/`. Routes, booking, and tickets retain accurate availability notices. Shared mobile and desktop navigation use reversed URLs. The page keeps its existing mobile-first visual design, reusable icons, and Django session shell.

Relevant files:

- `apps/dashboard/views.py`, `forms.py`, `navigation.py`: protected page, search form, navigation.
- `apps/vehicles/nearby.py`, `api/serializers.py`, `api/views.py`: spatial service and API.
- `templates/passenger/home.html`, `partials/nearby_buses.html`: page and reusable card/state markup.
- `static/js/nearby.js`, `static/css/app.css`: browser consent/search logic and styling.
- `tests/test_passenger_home.py`, `tests/test_nearby_vehicles.py`: access, safe rendering, API and PostGIS tests.
- `tests/browser/nearby_home.py`: optional isolated Chrome permission and layout checks.

No schema migration is required. See [NEARBY_VEHICLES.md](NEARBY_VEHICLES.md) for the request/response contract, spatial-query design, freshness policy, setup, and validation commands.
