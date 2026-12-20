# Operator overview

`/operator/` renders the desktop-first Django Template operations overview. The sidebar includes Overview, Live Fleet, Vehicles, Routes, Trips, Bookings, Seat Monitoring, Analytics, Alerts, Community, Devices and Settings. Shared navigation and small-screen offcanvas controls are retained.

The overview uses real ORM data even when the development frontend exposes example data on other preview pages. Empty metrics/panels show **No data available**; no sample bookings, ridership, occupancy, route performance or alert counts are substituted into the overview.

## Summary definitions

- **Total Vehicles:** all registered vehicle records, including retired/disabled units.
- **Active Vehicles:** enabled vehicles whose stored status is Available or In Service. GPS freshness is reported separately.
- **Bookings Today:** bookings created during the local operating day, across all statuses. An existing booking history with none today yields a measured zero; no booking records at all yields No data available.
- **Passengers Today:** No data available. Booking records do not establish actual boardings.
- **Average Occupancy:** arithmetic mean of measured per-vehicle occupied-seat percentages. Vehicles qualify only when configured seat count equals capacity and every seat has a fresh, sufficiently confident EMPTY/OCCUPIED observation from a valid assigned Pi source. Missing/stale/low-confidence/partial observations never become empty seats. A fully observed empty vehicle has a legitimate zero occupancy.

The Live Fleet preview uses recorded GPS positions and current in-progress trips. Fleet records show up to six non-retired vehicles, current route, GPS freshness and occupancy only when coverage is complete. Fleet Status partitions all vehicle records by stored status; disabled state is not confused with GPS connectivity.

Recent Activity combines actual booking creation records with the most recent GPS/inference receipt per vehicle. It does not fabricate status transitions, payment confirmations, boardings or revenue and does not query/expose passenger contact information.

The data service uses eight queries on populated fleets regardless of preview row count. Aggregations, correlated GPS/observation lookups, joined activity relationships, and sliced trip prefetches avoid per-vehicle/per-seat queries. The overview map uses the existing bounded tracking snapshot service. Data is timestamped as a snapshot and updated by the Refresh action; the Full Fleet Map links to the existing fleet workspace.

## Regional frontend examples

Frontend examples use Uttara–Mirpur 10, Gabtoli–Mohakhali, Dhaka–Mymensingh and Mymensingh–Netrokona. Bus, stop, ticket and map examples share regional definitions. Map coordinates in the example provider are approximate illustrations, not real telemetry. Stored route/vehicle records are never renamed to match examples.

Computer Vision remains Training and Testing; Raspberry Pi remains Integration in Progress. These known project statuses do not imply measured production readiness.

## Checks

```bash
python manage.py test tests.test_operator_overview tests.test_ui_foundation tests.test_foundation
python tests/browser/operator_overview.py
```

Tests cover empty states, actual-zero semantics, local-day boundaries, complete occupancy coverage, GPS validity/staleness, current-trip selection, fleet partitions, query bounds, permissions, escaping, activity provenance and sidebar composition. Chrome checks exercise desktop/mobile layout and navigation and validate that regional bus/map/ticket examples agree. No new migration or Node.js dependency is needed.
