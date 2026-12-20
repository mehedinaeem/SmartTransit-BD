"""Independent physical observations, reservation state and resolved seat state."""
from django.db import models


class SeatState(models.TextChoices):
    AVAILABLE = 'AVAILABLE', 'Available'
    RESERVED = 'RESERVED', 'Reserved'
    OCCUPIED = 'OCCUPIED', 'Occupied'
    BLOCKED = 'BLOCKED', 'Blocked'


class PhysicalState(models.TextChoices):
    EMPTY = 'EMPTY', 'Empty'
    OCCUPIED = 'OCCUPIED', 'Occupied'
    UNKNOWN = 'UNKNOWN', 'Unknown'


class BookingState(models.TextChoices):
    FREE = 'FREE', 'Free'
    RESERVED = 'RESERVED', 'Reserved'


def resolve_seat_state(*, blocked, booking_state, physical_state=PhysicalState.UNKNOWN):
    from .services.seat_reconciliation import reconcile_seat_state
    return reconcile_seat_state(blocked=blocked, booking_state=booking_state, physical_state=physical_state)
