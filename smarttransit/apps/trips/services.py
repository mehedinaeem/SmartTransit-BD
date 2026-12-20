"""Read-only trip services; seat availability is not a booking guarantee."""
from django.db.models import Exists, OuterRef
from django.utils import timezone

from apps.bookings.models import Booking
from apps.occupancy.states import BookingState, PhysicalState, resolve_seat_state
from apps.vehicles.models import Seat
from apps.occupancy.services.observations import annotate_observations, physical_state_for_seat


def get_trip_seat_states(trip, *, include_confidence=False):
    """Return ordered seat states in one query, independently of layout size.

    Physical state uses recent, confident inference or falls back to UNKNOWN.
    Fare is the trip's per-seat BDT fare, or None when not configured.
    """
    if trip.pk is None:
        raise ValueError('Seat states require a saved trip.')
    active_booking = Booking.objects.filter(
        trip_id=trip.pk, seat_id=OuterRef('pk'), status__in=Booking.ACTIVE_STATUSES,
    )
    now = timezone.now()
    seats = annotate_observations(Seat.objects.filter(vehicle_id=trip.vehicle_id), now=now).annotate(
        has_active_booking=Exists(active_booking),
    ).order_by('row', 'column', 'pk')
    results = []
    for seat in seats:
        booking_state = BookingState.RESERVED if seat.has_active_booking else BookingState.FREE
        physical_state = physical_state_for_seat(seat, now=now)
        results.append({
            'seat_id': seat.pk, 'seat_code': seat.seat_code,
            'row': seat.row, 'column': seat.column,
            'physical_state': physical_state, 'booking_state': booking_state,
            'final_state': resolve_seat_state(
                blocked=seat.blocked, booking_state=booking_state, physical_state=physical_state,
            ),
            'fare': trip.fare,
        })
        if include_confidence:
            results[-1]['confidence'] = seat.observed_confidence if physical_state != PhysicalState.UNKNOWN else None
    return results
