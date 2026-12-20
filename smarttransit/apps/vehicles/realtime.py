"""Committed GPS event construction and bounded, best-effort channel delivery."""
import asyncio
import logging
from datetime import timezone as dt_timezone

from asgiref.sync import async_to_sync
from channels.exceptions import ChannelFull
from channels.layers import get_channel_layer
from django.conf import settings
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)
VEHICLE_LOCATION_GROUP = "vehicles.locations"
CHANNEL_FAILURES = (RedisError, OSError, TimeoutError, ChannelFull)


def vehicle_location_payload(location, vehicle_code):
    def utc(value):
        return value.astimezone(dt_timezone.utc).isoformat().replace("+00:00", "Z")

    return {
        "type": "vehicle.location", "vehicle_id": vehicle_code,
        "latitude": location.location.y, "longitude": location.location.x,
        "speed": float(location.speed_kmh), "heading": float(location.heading),
        "satellites": location.satellites,
        "hdop": float(location.hdop) if location.hdop is not None else None,
        "gps_fix": location.gps_fix,
        "timestamp": utc(location.gps_timestamp), "received_at": utc(location.received_at),
    }


async def send_vehicle_location(payload):
    layer = get_channel_layer()
    if layer is None:
        logger.warning("Vehicle location channel layer is unavailable.")
        return False
    for attempt in range(2):
        try:
            await asyncio.wait_for(
                layer.group_send(VEHICLE_LOCATION_GROUP, {
                    "type": "vehicle.location", "payload": payload,
                }),
                timeout=settings.VEHICLE_WS_REDIS_TIMEOUT_SECONDS,
            )
            return True
        except CHANNEL_FAILURES:
            if attempt == 0:
                await asyncio.sleep(0.05)
    # Avoid logging Redis URLs, device credentials, or full location payloads.
    logger.warning("Vehicle location broadcast unavailable after bounded retries.")
    return False


def publish_vehicle_location(payload):
    return async_to_sync(send_vehicle_location)(payload)
