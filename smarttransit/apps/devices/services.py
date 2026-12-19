"""Device receipt-time helpers for trusted, authenticated server-side callers."""
from datetime import datetime

from django.db.models import Q
from django.utils import timezone

from .models import Device


def get_device_last_seen(device):
    """Read authoritative receipt time; unknown identifiers raise DoesNotExist."""
    device_id = getattr(device, "pk", device)
    return Device.objects.values_list("last_seen", flat=True).get(pk=device_id)


def mark_device_seen(device, *, seen_at=None):
    """Atomically advance last_seen for an active device without moving backward.

    seen_at must be a trusted server receipt timestamp, never the GNSS timestamp.
    This helper does not authenticate callers or authorize vehicle associations.
    """
    if seen_at is None:
        seen_at = timezone.now()
    if not isinstance(seen_at, datetime) or timezone.is_naive(seen_at):
        raise ValueError("Use a timezone-aware server receipt time.")
    device_id = getattr(device, "pk", device)
    if device_id is None:
        raise ValueError("A saved device identifier is required.")
    changed = Device.objects.filter(pk=device_id, active=True).filter(
        Q(last_seen__isnull=True) | Q(last_seen__lt=seen_at),
    ).update(last_seen=seen_at)
    if changed and isinstance(device, Device):
        device.last_seen = seen_at
    return bool(changed)
