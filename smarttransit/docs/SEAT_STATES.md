# Trip seat states

`apps.trips.services.get_trip_seat_states(trip)` returns the vehicle's physical seat layout ordered by row, column and primary key. Its ORM `Exists` annotation resolves active reservations in a single query; it does not load passengers or query once per seat.

`GET /api/v1/trips/<trip_id>/seats/` requires a session and the existing public transport capability. It returns a JSON array with exactly these fields per seat:

```json
{
  "seat_id": 1,
  "seat_code": "A1",
  "row": 1,
  "column": 1,
  "physical_state": "UNKNOWN",
  "booking_state": "RESERVED",
  "final_state": "RESERVED",
  "fare": "65.50"
}
```

The endpoint performs two domain queries: trip lookup and annotated seats. An empty layout returns `[]`. Unknown trips, inactive routes/vehicles and retired vehicles return 404. Responses disable caching and expose no booking owners. Mutating HTTP methods are unsupported.

## Policy

The authoritative [seat reconciliation engine](OCCUPANCY.md) combines manual blocking, physical states `EMPTY`/`OCCUPIED`/`UNKNOWN`, and booking states `FREE`/`RESERVED`. Manual blocking wins, followed by confident physical occupancy, then active reservations. Empty/free seats are available. Unknown/free seats retain the prototype's booking-only availability fallback; unknown/reserved seats remain reserved.

Fresh, sufficiently confident Raspberry Pi inference metadata supplies physical state. Missing/stale/low-confidence observations become `UNKNOWN`, never a fabricated `EMPTY`. No aggregate trip count is used to infer individual seat occupancy. Both active-booking checks and latest observation lookups stay within the single annotated query.

## Storage

`Trip.fare` is a nonnegative per-seat BDT decimal, serialized as a two-decimal string. A missing fare returns JSON `null`; zero explicitly represents a free trip.

`Booking` records a trip, seat, passenger and status (`PENDING`, `CONFIRMED`, `CANCELLED`, `COMPLETED`). A partial unique database constraint prevents multiple active reservations for the same trip and seat. Cancelled/completed records do not reserve a seat; historical records can coexist with a new active reservation. Pending and confirmed bookings have no implicit expiry in this prototype. The model validates that the seat belongs to the trip's vehicle; trusted ORM writers must call `full_clean()` before saving to enforce this cross-table invariant. State resolution only returns seats belonging to the trip's vehicle.

The [booking API](BOOKINGS.md) now creates pending reservations under row locks and an active-booking uniqueness constraint. No real payments are processed. A seat snapshot does not guarantee later reservation success.

Apply migrations:

```bash
python manage.py migrate
```

Run tests:

```bash
python manage.py test tests.test_trip_seat_states
```
