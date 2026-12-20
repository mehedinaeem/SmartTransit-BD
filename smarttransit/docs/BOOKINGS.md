# Safe prototype bookings

`POST /api/v1/bookings/` requires a signed-in account with `BOOK_SEATS` capability and a valid CSRF token. The account is taken from the session, never the request body.

```json
{
  "trip_id": 1,
  "seat_id": 1,
  "passenger_name": "Ayesha Rahman",
  "phone": "01712345678",
  "payment_method": "BKASH",
  "email": "ayesha@example.com"
}
```

Email is optional. Payment methods: `BKASH`, `NAGAD`, `CARD`, `CASH`. These are stored prototype choices; no gateway, payment collection or automatic paid confirmation exists. Every new reservation is `PENDING` and returns HTTP 201 with `id`, `reference`, `trip_id`, `seat_id`, `passenger_name`, `phone`, `payment_method`, `status`, `fare` and `created_at`. Fare is copied from the trip at booking time as a BDT decimal string. A zero fare is valid; an unconfigured fare returns 409 `FARE_NOT_CONFIGURED`.

Booking references have the form `STB-YYYY-XXXXX`: local calendar year and five uppercase alphanumeric characters. A database unique constraint guards references. Creation retries a reference collision up to five times using transaction savepoints; exhausted retries return 503 and leave no new reservation.

## Concurrency and eligibility

`apps.bookings.services.create_booking` uses `transaction.atomic()` and `select_for_update()`. It locks the trip, its joined vehicle/route eligibility records and then the physical seat, before checking active reservations. Locks persist until commit. This deliberately serializes requests sharing these eligibility records in the prototype. Other writers must follow the same lock order.

A conditional database uniqueness constraint permits at most one `PENDING` or `CONFIRMED` reservation per trip and seat, even when a writer bypasses the service. Constraint collisions are translated to the same seat-conflict response. Reference retries use nested savepoints so a uniqueness error never leaves the outer transaction unusable.

Blocked seats, seats with a fresh confident occupied observation, and seats with a pending/confirmed reservation return HTTP 409 with exactly:

```json
{
  "code": "SEAT_NOT_AVAILABLE",
  "message": "This seat is no longer available."
}
```

Only scheduled/in-progress trips with an active route and usable active vehicle are bookable. Cancelled/completed trips, inactive routes/vehicles and retired/maintenance vehicles return 409 `TRIP_NOT_BOOKABLE`. A nonexistent trip returns 404. A missing seat or a seat belonging to another vehicle returns 400. Invalid/missing request fields return 400. Anonymous, inactive and unauthorized accounts return 403; non-POST methods return 405. Responses disable caching.

Statuses are `PENDING`, `CONFIRMED`, `CANCELLED`, `COMPLETED`. Pending and confirmed both produce `RESERVED` in the existing seat-state service. Cancelled/completed records release the seat. Pending reservations have no implicit expiry in this prototype. Real payment confirmation and cancellation APIs remain future work. The [Django checkout pages](BOOKING_PAGES.md) submit through this same booking service and display owner-only digital tickets.

## Migration and validation

`bookings.0002_safe_booking` preserves earlier `ACTIVE` reservations as `CONFIRMED`, assigns unique references and copies contact/fare data from the related account/trip. Legacy payment method remains null because no payment choice was recorded. This migration does not claim payment was processed.

```bash
python manage.py migrate
python manage.py test tests.test_bookings tests.test_trip_seat_states
```

Tests cover successful creation, pending/confirmed conflicts, blocked/invalid seats, invalid/cancelled/completed trips, eligibility, payment choices, price snapshots, CSRF/permissions, reference collision rollback/retry, migration preservation and two simultaneous HTTP requests using independent PostgreSQL connections. The concurrent pair must return exactly one 201 and one 409, with one active reservation stored.
