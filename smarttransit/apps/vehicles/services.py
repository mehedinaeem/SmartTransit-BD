"""GPS reads and freshness policy; transactional packet writes live in ingestion.py."""
from datetime import datetime, timedelta

from django.conf import settings
from django.utils import timezone

from .models import VehicleLocation


def _aware_time(value):
    if value is None:
        return timezone.now()
    if not isinstance(value, datetime) or timezone.is_naive(value):
        raise ValueError("Use a timezone-aware reference time.")
    return value


def get_latest_vehicle_location(vehicle, *, require_fix=True, at=None):
    """Return the latest usable GNSS sample, or None, in one bounded query.

    Ordering is capture time, receipt time, then UUID. Delayed uploads cannot
    replace a newer captured position. An explicit `at` also supports as-of reads.
    """
    at = _aware_time(at)
    vehicle_id = getattr(vehicle, "pk", vehicle)
    if vehicle_id is None:
        raise ValueError("A vehicle identifier is required.")
    queryset = VehicleLocation.objects.filter(
        vehicle_id=vehicle_id,
        received_at__lte=at,
        gps_timestamp__lte=at + timedelta(seconds=settings.GPS_FUTURE_TOLERANCE_SECONDS),
    )
    if require_fix:
        queryset = queryset.filter(gps_fix=True)
    return queryset.order_by("-gps_timestamp", "-received_at", "-id").first()


def is_gps_stale(location, *, at=None, stale_after=None):
    """Use GNSS age, not upload age. Missing/invalid/future samples are stale."""
    at = _aware_time(at)
    if stale_after is None:
        stale_after = timedelta(seconds=settings.GPS_STALE_AFTER_SECONDS)
    if not isinstance(stale_after, timedelta) or stale_after <= timedelta(0):
        raise ValueError("stale_after must be a positive timedelta.")
    if location is None or not location.gps_fix or location.gps_timestamp is None:
        return True
    captured_at = _aware_time(location.gps_timestamp)
    if captured_at > at + timedelta(seconds=settings.GPS_FUTURE_TOLERANCE_SECONDS):
        return True
    return at - captured_at >= stale_after
