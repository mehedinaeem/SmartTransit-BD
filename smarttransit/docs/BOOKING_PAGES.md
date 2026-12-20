# Passenger checkout and digital tickets

The complete Django Template flow is:

Bus → Seat → Passenger Information → Payment Method → Confirmation → Digital Ticket

- `/app/booking/`: start instructions or checkout for `?trip_id=<id>&seat_id=<id>`.
- `/app/tickets/`: paginated owner-only booking/ticket list.
- `/app/tickets/<booking_reference>/`: owner-only digital ticket.
- `/app/tickets/<booking_reference>/qr/`: private server-generated QR SVG.

The seat picker, bus page, route cards, Home quick actions and Tickets navigation link to real pages. No React, Node.js, npm or frontend build step is required.

## Checkout

The server checks the selected seat against the authoritative reconciliation service before starting checkout. It stores up to five separate random flow IDs in the browser's server-backed Django session, scoped to the authenticated owner. Each flow progresses through passenger information, payment choice and final review. Hidden stage values do not grant permission to skip steps or alter the selected trip, seat or fare. CSRF protection applies to every POST. Back navigation retains validated entries.

Name and phone are required; email is optional and persisted on the booking. Email is not sent by this feature. Payment choices are bKash, Nagad, Card and Cash. Every stage clearly marks payment as **prototype**: no real gateway is connected, no money is collected, no card credentials are requested, and a successful reservation remains `PENDING`.

Final submission calls the existing atomic/row-locked booking service. It rechecks trip/seat eligibility, active bookings and current physical occupancy, so a seat taken after selection produces the standard 409. The fare is copied from the locked trip; a changed reviewed fare returns 409 and requires review/confirmation of the new amount. Successful form submission redirects before displaying confirmation. Refresh/back resubmission of a completed checkout resolves to the same stored booking. Competing requests still cannot create duplicate active reservations because of row locks and the database constraint.

## Tickets and QR

The digital ticket includes SmartTransit BD, booking reference, bus, route, passenger name, seat, departure, fare, booking status and QR code. Pending/cancelled status is displayed honestly. Payment choice is marked as prototype; the QR does not claim a payment was processed.

QR generation uses Python `qrcode` with its SVG backend, avoiding Pillow, external QR services and a JavaScript build. The QR encodes only the application name and booking reference. It is an identifier, not a bearer token or proof of payment. Both the ticket and QR lookup filter by the signed-in owner; even another admin account cannot view someone else's ticket through passenger URLs. Responses are private/non-cacheable. Cancellation/completion does not erase ticket history.

Lists use pagination and `select_related` for trip/vehicle/route/seat: two domain queries for the list and one for ticket details. No per-ticket queries are introduced.

## Setup and checks

```bash
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py test tests.test_booking_pages tests.test_bookings
python tests/browser/booking_flow.py
```

The optional Chrome smoke test uses real templates and fixture HTTP responses at 390×844 and 1440×1000, covering the complete navigation/form/QR UI. Django tests exercise the actual database/session/permission/CSRF flow, conflicts, fare changes, optional email, ownership, query counts and QR output. The Chrome driver uses Python's standard library and local DevTools pipes.
