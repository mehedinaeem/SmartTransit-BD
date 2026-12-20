"""Committed authoritative seat state delivery; no passenger/booking identities."""
import asyncio
import logging

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.conf import settings

from apps.vehicles.realtime import CHANNEL_FAILURES

logger = logging.getLogger(__name__)
OCCUPANCY_GROUP = 'occupancy.seats'


def trip_group(trip_id):
    return f'occupancy.trip.{trip_id}'


async def send_seat_states(payloads):
    layer = get_channel_layer()
    if layer is None:
        logger.warning('Occupancy channel layer is unavailable.')
        return False
    for payload in payloads:
        for group in [OCCUPANCY_GROUP, trip_group(payload['trip_id'])]:
            for attempt in range(2):
                try:
                    await asyncio.wait_for(layer.group_send(group, {'type': 'seat.state', 'payload': payload}),
                                           timeout=settings.VEHICLE_WS_REDIS_TIMEOUT_SECONDS)
                    break
                except CHANNEL_FAILURES:
                    if attempt == 0:
                        await asyncio.sleep(.05)
                    else:
                        logger.warning('Seat state broadcast unavailable after bounded retries.')
                        return False
    return True


def publish_seat_states(payloads):
    return async_to_sync(send_seat_states)(payloads)
