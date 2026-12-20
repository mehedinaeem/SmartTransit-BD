"""Session-authenticated read-only seat deltas and trip-scoped recovery snapshots."""
import asyncio
from contextlib import suppress
from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from django.conf import settings

from apps.accounts.permissions import Capability, has_capability
from apps.vehicles.consumers import VehicleLocationConsumer
from .realtime import OCCUPANCY_GROUP, trip_group
from .services.live_states import public_trips, refresh_public_trips, trip_snapshot


@database_sync_to_async
def is_public_trip(trip_id):
    return public_trips().filter(pk=trip_id).exists()


occupancy_snapshot = database_sync_to_async(trip_snapshot)
refresh_global_states = database_sync_to_async(refresh_public_trips)


class OccupancyConsumer(VehicleLocationConsumer):
    group_name = OCCUPANCY_GROUP
    stream_description = 'seat state'
    refresh_task = None
    trip_id = None

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            await self.stop_refresh()

    async def connect(self):
        user = self.scope.get('user')
        if user is None or not has_capability(user, Capability.VIEW_PUBLIC_TRANSPORT):
            await super().connect()  # Reuse the existing 4401/4403 denial policy.
            return
        try:
            raw_query = self.scope.get('query_string', b'')
            if len(raw_query) > 256:
                raise ValueError()
            query = parse_qs(raw_query.decode('utf-8'), max_num_fields=5, keep_blank_values=True)
            if query:
                if set(query) != {'trip_id'} or len(query['trip_id']) != 1:
                    raise ValueError()
                self.trip_id = int(query['trip_id'][0])
                if not 0 < self.trip_id <= 9223372036854775807:
                    raise ValueError()
                self.group_name = trip_group(self.trip_id)
                if not await is_public_trip(self.trip_id):
                    await self.close(code=4404)
                    return
        except (ValueError, UnicodeError):
            await self.close(code=4400)
            return
        await super().connect()
        if self.connected:
            await self.send_snapshot()
            if self.connected:
                self.refresh_task = asyncio.create_task(self.refresh_loop())

    async def send_snapshot(self):
        if self.trip_id is None:
            await refresh_global_states()
            return
        snapshot = await occupancy_snapshot(self.trip_id)
        if snapshot is None:
            await self.close(code=4404)
        elif self.connected:
            await self.send_json(snapshot)

    async def refresh_loop(self):
        try:
            while self.connected:
                await asyncio.sleep(settings.OCCUPANCY_WS_REFRESH_SECONDS)
                if self.connected:
                    await self.send_snapshot()
        except asyncio.CancelledError:
            raise
        except Exception:
            # A failed refresh must not leave a silently stale connection open.
            if self.connected:
                await self.close(code=1013)

    async def stop_refresh(self):
        task, self.refresh_task = self.refresh_task, None
        if task and task is not asyncio.current_task():
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    async def disconnect(self, close_code):
        await self.stop_refresh()
        await super().disconnect(close_code)

    async def seat_state(self, event):
        payload = event.get('payload')
        if (not isinstance(payload, dict) or payload.get('type') != 'seat.state'
                or payload.get('final_state') not in ['AVAILABLE', 'RESERVED', 'OCCUPIED', 'BLOCKED']):
            return
        if self.trip_id is not None and str(payload.get('trip_id')) != str(self.trip_id):
            return
        if self.connected:
            await self.send_json(payload)
