# Passenger routes and bus details

Session-protected, read-only pages:

- `/app/routes/`: active routes, ordered stops, and public buses on current in-progress trips.
- `/app/bus/<vehicle_id>/`: vehicle UUID, current route, status, latest valid GPS speed/age, occupancy, ordered progress, and seat layout.

`apps.dashboard.services` owns ORM reads. Routes use three queries with prefetched stops/trips and `select_related('vehicle')`. Bus details use four queries with seats and route stops prefetched, route/next stop joined, and latest GPS fields selected through indexed correlated subqueries. Counts remain bounded as the fleet grows. Invalid fixes, future receipts and captures beyond the configured tolerance are excluded; stale readings are explicitly labeled.

Apply the new nullable trip fields with `python manage.py migrate`. Set `Trip.occupied_seats` and `Trip.next_stop` through the existing Django admin or a trusted writer. Model validation requires occupancy within vehicle capacity and a next stop belonging to the trip's route. ORM writers should call `full_clean()` before saving; the read service also suppresses inconsistent values. No data is seeded. Unknown occupancy and progress remain unavailable. Earlier ordered stops are Completed, the selected stop is Next Stop, later stops are Upcoming, and the final stop is Destination. These are reported journey values, not estimates derived from GPS.

Track Live opens the existing map with the bus selected. View Seats opens the stored physical layout and labels blocked seats; individual occupied seats are not inferred from the aggregate count. Book Ticket displays the existing feature notice because booking transactions are not implemented. GPS age on the details page is measured at page load; Track Live provides ongoing updates.

Validation:

```bash
python manage.py check
python manage.py test tests.test_passenger_routes tests.test_passenger_home tests.test_live_tracking
```
