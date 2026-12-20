"""Serialized projection refresh and after-commit change notifications."""
from django.db import transaction

from apps.occupancy.models import TripSeatState
from apps.occupancy.realtime import publish_seat_states
from apps.trips.models import Trip
from apps.trips.services import get_trip_seat_states
from apps.vehicles.models import Vehicle

STATE_FIELDS = ('physical_state', 'booking_state', 'final_state', 'confidence')


def public_trips():
    return Trip.objects.filter(vehicle__active=True, route__active=True).exclude(vehicle__status=Vehicle.Status.RETIRED)


@transaction.atomic
def trip_snapshot(trip_id):
    """One query per layout, bulk projection writes, serialized per trip.

    Returns None when a trip stops being public. Revisions advance for any
    effective state metadata change, but deltas publish only final-state changes.
    """
    trip = public_trips().select_related('vehicle', 'route').select_for_update(of=('self',)).filter(pk=trip_id).first()
    if trip is None:
        return None
    states = get_trip_seat_states(trip, include_confidence=True)
    previous = {row.seat_id: row for row in TripSeatState.objects.filter(trip=trip)}
    inserts, updates, changed, payloads = [], [], [], []
    for state in states:
        row = previous.get(state['seat_id'])
        old_final = row.final_state if row else None
        if row is None:
            row = TripSeatState(trip=trip, seat_id=state['seat_id'], **{key: state[key] for key in STATE_FIELDS})
            inserts.append(row)
        elif any(getattr(row, key) != state[key] for key in STATE_FIELDS):
            for key in STATE_FIELDS:
                setattr(row, key, state[key])
            row.revision += 1
            updates.append(row)
        payload = {
            'type': 'seat.state', 'vehicle_id': trip.vehicle.vehicle_code, 'trip_id': str(trip.pk),
            'seat_id': state['seat_code'], 'physical_state': row.physical_state,
            'booking_state': row.booking_state, 'final_state': row.final_state,
            'confidence': float(row.confidence) if row.confidence is not None else None,
            'revision': row.revision,
        }
        payloads.append({**payload, 'fare': str(state['fare']) if state['fare'] is not None else None})
        # A newly discovered normal available seat seeds the baseline quietly.
        if old_final != row.final_state and (old_final is not None or row.final_state != 'AVAILABLE'):
            changed.append(payload)
    TripSeatState.objects.bulk_create(inserts)
    if updates:
        TripSeatState.objects.bulk_update(updates, [*STATE_FIELDS, 'revision'])
    if changed:
        transaction.on_commit(lambda: publish_seat_states(changed), robust=True)
    return {
        'type': 'seat.snapshot', 'trip_id': str(trip.pk), 'vehicle_id': trip.vehicle.vehicle_code,
        'selection_enabled': trip.status in [Trip.Status.SCHEDULED, Trip.Status.IN_PROGRESS]
                             and trip.vehicle.status != Vehicle.Status.MAINTENANCE,
        'seats': payloads,
    }


def reconcile_vehicle(vehicle_id):
    for trip_id in public_trips().filter(vehicle_id=vehicle_id,
        status__in=[Trip.Status.SCHEDULED, Trip.Status.IN_PROGRESS]).values_list('pk', flat=True):
        trip_snapshot(trip_id)


def schedule_vehicle_reconciliation(vehicle_id):
    transaction.on_commit(lambda: reconcile_vehicle(vehicle_id), robust=True)


def refresh_public_trips():
    """Global monitors also drive time-based freshness changes while connected."""
    for trip_id in public_trips().filter(
        status__in=[Trip.Status.SCHEDULED, Trip.Status.IN_PROGRESS],
    ).values_list('pk', flat=True):
        trip_snapshot(trip_id)
