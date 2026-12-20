# Passenger seat selection and reusable seat map

`/app/trip/<trip_id>/seats/` is a session-protected Django Template page. Bus details and route cards link to the page. It uses `get_trip_seat_states(trip)` as the authoritative source; rendering uses two queries total, including the joined trip/vehicle/route lookup. No database migration is needed for this UI.

The map preserves the vehicle's configured seat codes, rows, columns, and missing positions. Standard columns 1–2 sit left of the aisle and columns 3–4 right of it. Wider configured rows retain extra columns, with scrolling contained inside the map on smaller screens. The driver sits at the front right.

Available seats are native keyboard-accessible buttons. Reserved, occupied and blocked seats are disabled and labeled with their state. Color is paired with visible labels and a legend. Small vanilla JavaScript supports selecting one seat, switching seats and deselecting it; `SELECTED` is a local presentation state and never changes the stored/API seat state. The selected seat and BDT fare are announced through a live summary. Unknown fares disable Continue Booking; a configured zero fare is valid. Cancelled and completed trips show a read-only map. Browser history restoration reloads the snapshot rather than restoring an old local selection.

Continue Booking becomes enabled for a priced selection and opens the [passenger checkout](BOOKING_PAGES.md). Selection alone does not reserve a seat. Availability starts with the server-rendered snapshot and receives authoritative [live seat updates](OCCUPANCY_REALTIME.md); the booking service rechecks eligibility, reservations and physical state transactionally at submission. Payment choices are marked as prototype; no real gateway is connected.

## Operator reuse

The presentation helper has no passenger or request dependencies:

```python
from apps.occupancy.presentation import build_seat_layout
from apps.trips.services import get_trip_seat_states

context['seat_rows'] = build_seat_layout(get_trip_seat_states(trip))
```

An operator page can include the same component in read-only mode (the default):

```django
{% load static %}
<link rel="stylesheet" href="{% static 'css/seats.css' %}">
{% include 'components/seat_map.html' with seat_rows=seat_rows selectable=False only %}
```

Monitoring mode renders labeled spans rather than selection buttons and needs no JavaScript. The component renders `OCCUPIED` from the authoritative reconciliation service, using fresh confident inference metadata; missing/stale/low-confidence observations remain `UNKNOWN`. Operator views remain responsible for their own access controls and trip scope.

Passenger selection uses `selectable=True` inside a `data-seat-picker` wrapper with the summary controls in `passenger/trip_seats.html`, plus `static/js/seats.js`. Component styles and JavaScript selectors are scoped so multiple maps can coexist.

## Validation

```bash
python manage.py test tests.test_seat_selection tests.test_passenger_routes tests.test_trip_seat_states
python tests/browser/seat_selection.py
```

The optional browser smoke test needs Google Chrome, uses temporary HTML fixtures (no database), and verifies selection, switching, deselection, disabled states, unknown/free fares, Continue Booking, read-only reuse, aisle geometry, touch targets and overflow at mobile/desktop sizes.

A selected seat becoming reserved, occupied or blocked is automatically deselected, with the exact availability message and Continue Booking disabled. WebSocket reconnect snapshots and server-side periodic refresh handle missed events and observation expiry.
