"""Read-only session-authenticated transport stream; no ingestion/domain writes."""
import asyncio
import json
import logging

from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django.conf import settings

from apps.accounts.permissions import Capability, has_capability

from .realtime import CHANNEL_FAILURES, VEHICLE_LOCATION_GROUP

logger = logging.getLogger(__name__)


def reject_json_constant(value):
    raise ValueError("Non-finite JSON value")


class VehicleLocationConsumer(AsyncJsonWebsocketConsumer):
    group_name = VEHICLE_LOCATION_GROUP
    stream_description = 'vehicle location'

    async def __call__(self, scope, receive, send):
        self.connected = False
        self.group_attempted = False
        self.close_sent = False
        try:
            await super().__call__(scope, receive, send)
        except CHANNEL_FAILURES:
            logger.warning("Vehicle stream channel connection interrupted.")
            self.connected = False
            if not self.close_sent:
                self.close_sent = True
                try:
                    await send({"type": "websocket.close", "code": 1013})
                except (OSError, RuntimeError):
                    pass  # The peer may already have disconnected.
        finally:
            await self.discard_group()

    async def close(self, code=None, reason=None):
        self.connected = False
        self.close_sent = True
        await super().close(code=code, reason=reason)

    async def connect(self):
        user = self.scope.get("user")
        if user is None or not user.is_authenticated:
            await self.close(code=4401)
            return
        if not has_capability(user, Capability.VIEW_PUBLIC_TRANSPORT):
            await self.close(code=4403)
            return
        if self.channel_layer is None:
            await self.close(code=1013)
            return
        if not await self.join_group():
            return
        await self.accept()
        self.connected = True

    async def join_group(self):
        self.group_attempted = True
        try:
            await asyncio.wait_for(
                self.channel_layer.group_add(self.group_name, self.channel_name),
                timeout=settings.VEHICLE_WS_REDIS_TIMEOUT_SECONDS,
            )
            return True
        except CHANNEL_FAILURES:
            logger.warning("Vehicle stream group is temporarily unavailable.")
            self.connected = False
            await self.close(code=1013)
            return False

    async def discard_group(self):
        if not self.group_attempted:
            return
        self.group_attempted = False
        try:
            await asyncio.wait_for(
                self.channel_layer.group_discard(self.group_name, self.channel_name),
                timeout=settings.VEHICLE_WS_REDIS_TIMEOUT_SECONDS,
            )
        except CHANNEL_FAILURES:
            logger.warning("Vehicle stream group cleanup deferred to Redis expiry.")

    async def disconnect(self, close_code):
        self.connected = False
        await self.discard_group()

    async def receive(self, text_data=None, bytes_data=None, **kwargs):
        if not self.connected:
            return
        try:
            size = len(bytes_data) if bytes_data is not None else len((text_data or "").encode("utf-8"))
        except UnicodeError:
            await self.message_error("malformed_message", "Send valid JSON text.")
            return
        if size > settings.VEHICLE_WS_MAX_MESSAGE_BYTES:
            await self.close(code=1009)
            return
        if bytes_data is not None:
            await self.message_error("unsupported_message", "Binary messages are not supported.")
            return
        try:
            content = json.loads(text_data or "", parse_constant=reject_json_constant)
        except (ValueError, RecursionError):
            await self.message_error("malformed_message", "Send a JSON object such as {\"type\":\"ping\"}.")
            return
        await self.receive_json(content)

    async def receive_json(self, content, **kwargs):
        if not isinstance(content, dict):
            await self.message_error("malformed_message", "Messages must be JSON objects.")
        elif content == {"type": "ping"}:
            # Refresh group expiry and detect broken broker connections on heartbeat.
            if await self.join_group():
                await self.send_json({"type": "pong"})
        else:
            await self.message_error("unsupported_message", f"This is a read-only {self.stream_description} stream.")

    async def message_error(self, code, detail):
        await self.send_json({"type": "error", "code": code, "detail": detail})

    async def vehicle_location(self, event):
        payload = event.get("payload")
        if not isinstance(payload, dict) or payload.get("type") != "vehicle.location":
            logger.warning("Ignoring malformed internal vehicle stream event.")
            return
        if self.connected:
            await self.send_json(payload)
