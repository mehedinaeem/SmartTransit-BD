"""Atomic Raspberry Pi metadata ingestion, rechecked against locked identities."""
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import APIException, AuthenticationFailed, PermissionDenied, ValidationError

from apps.devices.models import Device
from apps.devices.services import mark_device_seen
from apps.occupancy.models import OccupancyEvent
from apps.occupancy.services.live_states import schedule_vehicle_reconciliation
from apps.vehicles.models import Seat, Vehicle


class OccupancyConflict(APIException):
    status_code = 409
    default_detail = 'Different inference metadata already exists for this device, seat and timestamp.'


@transaction.atomic
def ingest_occupancy(authenticated_device, packet, *, received_at=None):
    received_at = received_at or timezone.now()
    timestamp = packet['timestamp']
    if timezone.is_naive(timestamp) or timezone.is_naive(received_at):
        raise ValidationError({'timestamp': 'Timezone-aware capture and receipt times are required.'})
    if timestamp > received_at + timedelta(seconds=settings.OCCUPANCY_FUTURE_TOLERANCE_SECONDS):
        raise ValidationError({'timestamp': 'The timestamp is too far in the future.'})
    if timestamp < received_at - timedelta(seconds=settings.OCCUPANCY_MAX_PACKET_AGE_SECONDS):
        raise ValidationError({'timestamp': 'The inference packet is too old.'})
    # Vehicle -> Device -> Seats matches hardware lock order and keeps inference
    # writes serialized with booking's vehicle and physical-seat locks.
    try:
        vehicle = Vehicle.objects.select_for_update().get(pk=authenticated_device.vehicle_id)
        device = Device.objects.select_for_update().get(pk=authenticated_device.pk)
    except (Device.DoesNotExist, Vehicle.DoesNotExist):
        raise AuthenticationFailed('Invalid device assignment.') from None
    if (not device.active or device.key_id != authenticated_device.key_id
            or device.device_key_hash != authenticated_device.device_key_hash):
        raise AuthenticationFailed('Device credentials are no longer active.')
    if device.device_type != Device.DeviceType.RASPBERRY_PI or device.vehicle_id != vehicle.pk:
        raise PermissionDenied('An active Raspberry Pi assigned to this vehicle is required.')
    if packet['vehicle_id'].casefold() != vehicle.vehicle_code.casefold():
        raise PermissionDenied('This device is not assigned to the requested vehicle.')
    if not vehicle.active or vehicle.status == Vehicle.Status.RETIRED:
        raise PermissionDenied('This vehicle is not active.')
    seats = {seat.seat_code.casefold(): seat for seat in Seat.objects.select_for_update().filter(
        vehicle=vehicle,
    ).order_by('pk')}
    if any(item['seat_id'].casefold() not in seats for item in packet['seats']):
        raise ValidationError({'seats': 'Every seat must belong to the assigned vehicle.'})
    existing = {event.seat_id: event for event in OccupancyEvent.objects.filter(
        device=device, timestamp=timestamp,
    )}
    events = []
    for item in packet['seats']:
        seat = seats[item['seat_id'].casefold()]
        previous = existing.get(seat.pk)
        if previous:
            if (previous.vehicle_id != vehicle.pk or previous.physical_state != item['physical_state']
                    or previous.confidence != item['confidence'] or previous.model_version != packet['model_version']):
                raise OccupancyConflict()
        else:
            events.append(OccupancyEvent(vehicle=vehicle, device=device, seat=seat,
                timestamp=timestamp, received_at=received_at, model_version=packet['model_version'],
                physical_state=item['physical_state'], confidence=item['confidence']))
    OccupancyEvent.objects.bulk_create(events)
    if events:
        schedule_vehicle_reconciliation(vehicle.pk)
    mark_device_seen(device, seen_at=received_at)
    return {'success': True, 'vehicle_id': vehicle.vehicle_code, 'events_created': len(events),
            'duplicate': not events, 'received_at': received_at}
