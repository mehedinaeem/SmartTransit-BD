"""Latest qualified physical state, with bounded reads and no stale revival."""
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db.models import OuterRef, Subquery
from django.utils import timezone

from apps.devices.models import Device
from apps.occupancy.models import OccupancyEvent
from apps.occupancy.states import PhysicalState


def latest_observations(now):
    return OccupancyEvent.objects.filter(
        received_at__lte=now,
        timestamp__lte=now + timedelta(seconds=settings.OCCUPANCY_FUTURE_TOLERANCE_SECONDS),
        device__active=True, device__device_type=Device.DeviceType.RASPBERRY_PI,
        device__vehicle_id=OuterRef('vehicle_id'),
        vehicle_id=OuterRef('vehicle_id'), seat_id=OuterRef('pk'),
    ).order_by('-timestamp', '-received_at', '-pk')


def annotate_observations(seats, *, now):
    latest = latest_observations(now)
    return seats.annotate(
        observed_state=Subquery(latest.values('physical_state')[:1]),
        observed_confidence=Subquery(latest.values('confidence')[:1]),
        observed_at=Subquery(latest.values('timestamp')[:1]),
    )


def physical_state_for_seat(seat, *, now=None):
    now = now or timezone.now()
    from apps.vehicles.models import Seat
    if not hasattr(seat, 'observed_at'):
        seat = annotate_observations(Seat.objects.filter(pk=seat.pk), now=now).get()
    if (seat.observed_at is None or seat.observed_confidence is None
            or seat.observed_confidence < Decimal(str(settings.OCCUPANCY_MIN_CONFIDENCE))
            or seat.observed_at < now - timedelta(seconds=settings.OCCUPANCY_STALE_AFTER_SECONDS)):
        return PhysicalState.UNKNOWN
    return seat.observed_state if seat.observed_state in PhysicalState.values else PhysicalState.UNKNOWN
