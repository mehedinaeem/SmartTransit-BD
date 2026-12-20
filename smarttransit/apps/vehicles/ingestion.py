"""Transactional device telemetry, separate from HTTP and live broadcasting."""
from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.contrib.gis.geos import Point
from django.db import transaction
from django.db.models.functions import Lower
from rest_framework.exceptions import APIException, AuthenticationFailed, NotFound, PermissionDenied

from apps.devices.models import Device
from apps.devices.services import mark_device_seen

from .models import Vehicle, VehicleLocation
from .realtime import publish_vehicle_location, vehicle_location_payload
from .validators import validate_aware_timestamp


class StaleGPSPacket(APIException):
    status_code = 400
    default_detail = "The GNSS timestamp is too old for a new sample."
    default_code = "stale_packet"


class FutureGPSPacket(APIException):
    status_code = 400
    default_detail = "The GNSS timestamp is beyond the permitted future-clock tolerance."
    default_code = "future_timestamp"


class DuplicateGPSConflict(APIException):
    status_code = 409
    default_detail = "This device and GNSS timestamp already identify a different saved sample."
    default_code = "duplicate_packet_conflict"


@dataclass(frozen=True)
class IngestionResult:
    location: VehicleLocation
    vehicle: Vehicle
    duplicate: bool


def _same_sample(location, vehicle, packet):
    return (
        location.vehicle_id == vehicle.pk
        and location.location.x == packet["longitude"]
        and location.location.y == packet["latitude"]
        and location.speed_kmh == packet["speed"]
        and location.heading == packet["heading"]
        and location.satellites == packet["satellites"]
        and location.hdop == packet["hdop"]
        and location.gps_fix == packet["gps_fix"]
    )


@transaction.atomic
def ingest_vehicle_location(authenticated_device, packet, *, received_at):
    """Input is serializer-validated; receipt time is captured by the server.

    Lock order is Vehicle then Device. Exact retries return the original sample
    even after its freshness window, without changing either saved timestamp.
    """
    validate_aware_timestamp(received_at)
    candidate = Vehicle.objects.alias(normalized_code=Lower("vehicle_code")).filter(
        normalized_code=packet["vehicle_id"].lower(),
    ).first()
    if candidate is None:
        raise NotFound("Vehicle not found.")
    if candidate.pk != authenticated_device.vehicle_id:
        raise PermissionDenied("This device is not assigned to that vehicle.")
    vehicle = Vehicle.objects.select_for_update().get(pk=candidate.pk)
    try:
        device = Device.objects.select_for_update().get(pk=authenticated_device.pk)
    except Device.DoesNotExist:
        raise AuthenticationFailed("Invalid device key.") from None
    if (
        not device.active or device.key_id != authenticated_device.key_id
        or device.device_key_hash != authenticated_device.device_key_hash
    ):
        raise AuthenticationFailed("Invalid device key.")
    if device.device_type != Device.DeviceType.GPS_TRACKER:
        raise PermissionDenied("An active GPS tracker is required.")
    if device.vehicle_id != vehicle.pk:
        raise PermissionDenied("This device is not assigned to that vehicle.")
    if not vehicle.active:
        raise PermissionDenied("Vehicle is not active.")

    existing = VehicleLocation.objects.filter(device=device, gps_timestamp=packet["timestamp"]).first()
    if existing is not None:
        if not _same_sample(existing, vehicle, packet):
            raise DuplicateGPSConflict()
        mark_device_seen(device, seen_at=received_at)
        return IngestionResult(existing, vehicle, duplicate=True)

    if received_at - packet["timestamp"] >= timedelta(seconds=settings.GPS_MAX_PACKET_AGE_SECONDS):
        raise StaleGPSPacket()
    if packet["timestamp"] > received_at + timedelta(seconds=settings.GPS_FUTURE_TOLERANCE_SECONDS):
        raise FutureGPSPacket()

    location = VehicleLocation(
        vehicle=vehicle, device=device,
        location=Point(packet["longitude"], packet["latitude"], srid=4326),
        speed_kmh=packet["speed"], heading=packet["heading"],
        satellites=packet["satellites"], hdop=packet["hdop"], gps_fix=packet["gps_fix"],
        gps_timestamp=packet["timestamp"], received_at=received_at,
    )
    location.full_clean(exclude=["vehicle", "device"], validate_unique=False, validate_constraints=False)
    location.save()
    mark_device_seen(device, seen_at=received_at)
    payload = vehicle_location_payload(location, vehicle.vehicle_code)

    def broadcast_after_commit():
        publish_vehicle_location(payload)

    # Durable GPS writes must not become failed requests because Redis is down.
    transaction.on_commit(broadcast_after_commit, robust=True)
    return IngestionResult(location, vehicle, duplicate=False)
