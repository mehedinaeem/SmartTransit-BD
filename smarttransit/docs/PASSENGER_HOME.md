# Passenger home

## Entry point and authentication

`GET /app/` is named `dashboard:passenger-home` and uses `templates/passenger/home.html`. It requires an active session-authenticated user with `VIEW_PUBLIC_TRANSPORT`; all three existing roles may browse it. Anonymous requests redirect to sign-in. Successful sign-in now defaults to Home, while a safe explicit `next` destination remains supported. Profile remains at `/app/profile/`.

The greeting uses the current user's name. The page contains destination search, four quick actions, a nearby-bus list, and the Home/Routes/Live/Tickets/Profile mobile navigation. It does not expose an operator dashboard or additional transport APIs.

## Data service

`apps.dashboard.services.get_nearby_buses(query=...)` supplies a `NearbyBusesResult` containing immutable `NearbyBus` records. The three requested records are defined in the service, not in HTML:

| Vehicle | Route | Distance | ETA | Seats | Status |
| --- | --- | --- | --- | --- | --- |
| BUS-06 | JKKNIU → Mymensingh | 1.2 km | 6 min | 8 | Approaching |
| BUS-12 | Trishal → Mymensingh | 2.8 km | 12 min | 15 | — |
| BUS-19 | JKKNIU → Netrokona | 4.1 km | 18 min | 5 | — |

These are **demo context values**, not live vehicle locations, occupancy observations, or routing estimates. A visible source label explains that distances, arrival times, and seats are samples. No demo vehicles or bookings are inserted into PostgreSQL.

Replace the provider behind the same result contract when real nearby data is available. The future provider must use PostGIS spatial filtering/distance queries, enforce GNSS freshness, and obtain occupancy/ETA from their authoritative sources. The current service performs text filtering only; it does not compute geographic distances or infer a passenger's location.

## Search and states

`DestinationSearchForm` validates a bounded `q` query. Search matches destination, origin, and vehicle code case-insensitively, with multiple terms. Normal GET submission works without JavaScript. With HTMX, typing or submitting updates `#nearby-bus-results` and pushes the query into the URL while preserving the shell and current greeting.

The view returns a fragment only when `HX-Request=true` and `HX-Target=nearby-bus-results`. Other requests, including body/history restores, receive the complete document. Responses are non-cacheable.

- **Ready:** service-backed bus cards and the demo source notice.
- **Loading:** a real HTMX indicator and busy target state while a request is pending; no artificial loading delay in application code.
- **No search matches:** an empty state with a “Show all buses” recovery link.
- **No records:** “No data available” with a clear explanation.
- **Invalid search:** validation guidance without calling the provider.
- **Unavailable provider:** a sanitized error with a query-preserving retry action. `NearbyBusesUnavailable` is the provider's recoverable error contract; internal exception details are not displayed.

## Navigation and quick actions

`apps.dashboard.navigation` supplies labels, icons, destinations, and availability messages. Home, Live, and Profile resolve to implemented URLs. Live Tracking opens the [real GPS tracking page](LIVE_TRACKING.md). Routes, Tickets, Book Ticket, and My Tickets open the shared accessible modal with an accurate availability notice. Home itself still uses demo bus information; the live page reads actual database telemetry.

The mobile navigation displays all five destinations without horizontal scrolling. Desktop navigation uses the same items. Future implemented pages should replace the corresponding notice with a reversed URL in this one navigation layer.

## Files and validation

- `apps/dashboard/services.py`: demo provider and presentation records.
- `apps/dashboard/forms.py`: bounded search form.
- `apps/dashboard/views.py`: protected full-page/fragment rendering and state handling.
- `apps/dashboard/navigation.py`: reusable navigation and quick actions.
- `templates/passenger/home.html`: passenger page shell.
- `templates/passenger/partials/nearby_buses.html`: service-driven list/states.
- `templates/partials/error_state.html`: retryable error presentation.
- `static/css/app.css`, `static/js/app.js`: responsive appearance and notice handling.
- `tests/test_passenger_home.py`: service, view, permission, search, escaping, and state tests.

```bash
python manage.py check
python manage.py test tests.test_passenger_home
# With PostGIS available, verify the complete application:
python manage.py test tests
```

No schema change is required for the home page. Browser checks cover 320/390/768/1440px layouts, navigation notices, loading feedback, search and clearing, empty/error/retry flows, and normal GET search without JavaScript.
