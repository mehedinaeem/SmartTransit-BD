"""Pure authoritative policy; no database or computer-vision inference here."""
from apps.occupancy.states import BookingState, PhysicalState, SeatState


def reconcile_seat_state(*, blocked, physical_state, booking_state):
    if not isinstance(blocked, bool):
        raise ValueError('blocked must be a boolean.')
    if physical_state not in PhysicalState.values or booking_state not in BookingState.values:
        raise ValueError('Unrecognized physical or booking state.')
    if blocked:
        return SeatState.BLOCKED
    if physical_state == PhysicalState.OCCUPIED:
        return SeatState.OCCUPIED
    if booking_state == BookingState.RESERVED:
        return SeatState.RESERVED
    # EMPTY + FREE is available. UNKNOWN + FREE retains the prototype's
    # booking-only fallback, without claiming that a physical seat is empty.
    return SeatState.AVAILABLE
