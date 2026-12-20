"""Consumer lifecycle and broker failure contracts, without a live Redis dependency."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from channels.testing import WebsocketCommunicator
from django.contrib.auth.models import AnonymousUser
from django.test import SimpleTestCase, override_settings
from redis.exceptions import ConnectionError as RedisConnectionError

from apps.accounts.models import User
from apps.vehicles.consumers import VehicleLocationConsumer
from apps.vehicles.realtime import VEHICLE_LOCATION_GROUP, send_vehicle_location
from tests.channel_layers import IN_MEMORY_CHANNEL_LAYERS


PAYLOAD = {
    "type": "vehicle.location", "vehicle_id": "BUS-06",
    "latitude": 24.7441, "longitude": 90.4093, "speed": 32.5,
    "heading": 148.2, "satellites": 11, "hdop": 0.9, "gps_fix": True,
    "timestamp": "2026-12-19T12:30:00Z", "received_at": "2026-12-19T12:30:01Z",
}


@override_settings(CHANNEL_LAYERS=IN_MEMORY_CHANNEL_LAYERS)
class VehicleConsumerTests(SimpleTestCase):
    def setUp(self):
        # These unit tests inject a principal and deliberately have no database.
        # Real connection cleanup/session middleware is covered by integration tests.
        self.enterContext(patch("channels.consumer.aclose_old_connections", new=AsyncMock()))
        self.enterContext(patch("channels.generic.websocket.aclose_old_connections", new=AsyncMock()))
        layer = get_channel_layer()
        self.addCleanup(async_to_sync(layer.flush))

    def socket(self, user=None):
        communicator = WebsocketCommunicator(VehicleLocationConsumer.as_asgi(), "/ws/vehicles/")
        communicator.scope["user"] = user if user is not None else User(name="Passenger", role=User.Role.PASSENGER)
        return communicator

    async def test_active_passenger_operator_and_admin_can_connect(self):
        for role in User.Role:
            socket = self.socket(User(name="Reader", role=role))
            try:
                self.assertTrue((await socket.connect())[0])
                await socket.send_json_to({"type": "ping"})
                self.assertEqual(await socket.receive_json_from(), {"type": "pong"})
            finally:
                await socket.disconnect()

    async def test_anonymous_and_inactive_users_are_refused(self):
        for user, code in ((AnonymousUser(), 4401), (User(name="Disabled", is_active=False), 4403)):
            socket = self.socket(user)
            try:
                self.assertEqual(await socket.connect(), (False, code))
            finally:
                await socket.disconnect()

    async def test_fanout_and_disconnect_remove_group_membership(self):
        first, second = self.socket(), self.socket()
        await first.connect()
        await second.connect()
        layer = get_channel_layer()
        try:
            await layer.group_send(VEHICLE_LOCATION_GROUP, {"type": "vehicle.location", "payload": PAYLOAD})
            self.assertEqual(await first.receive_json_from(), PAYLOAD)
            self.assertEqual(await second.receive_json_from(), PAYLOAD)
            await first.disconnect()
            self.assertEqual(len(layer.groups[VEHICLE_LOCATION_GROUP]), 1)
            await layer.group_send(VEHICLE_LOCATION_GROUP, {"type": "vehicle.location", "payload": PAYLOAD})
            self.assertEqual(await second.receive_json_from(), PAYLOAD)
        finally:
            await second.disconnect()
        self.assertFalse(layer.groups.get(VEHICLE_LOCATION_GROUP))

    async def test_malformed_messages_do_not_crash_connection(self):
        socket = self.socket()
        await socket.connect()
        try:
            for text in ('{bad', '[]', 'null', '{"type":NaN}', '[' * 1500 + ']' * 1500):
                await socket.send_to(text_data=text)
                error = await socket.receive_json_from()
                self.assertEqual(error["type"], "error")
                self.assertEqual(error["code"], "malformed_message")
            await socket.send_json_to({"type": "ping"})
            self.assertEqual(await socket.receive_json_from(), {"type": "pong"})
        finally:
            await socket.disconnect()

    async def test_client_cannot_publish_or_choose_arbitrary_groups(self):
        sender, listener = self.socket(), self.socket()
        await sender.connect()
        await listener.connect()
        try:
            for content in (PAYLOAD, {"type": "subscribe", "group": "private"}):
                await sender.send_json_to(content)
                self.assertEqual((await sender.receive_json_from())["code"], "unsupported_message")
                self.assertTrue(await listener.receive_nothing(timeout=.05))
            await sender.send_to(bytes_data=b'hello')
            self.assertEqual((await sender.receive_json_from())["code"], "unsupported_message")
        finally:
            await sender.disconnect()
            await listener.disconnect()

    @override_settings(VEHICLE_WS_MAX_MESSAGE_BYTES=64)
    async def test_oversize_messages_close_with_1009(self):
        socket = self.socket()
        await socket.connect()
        await socket.send_to(text_data="a" * 65)
        self.assertEqual(await socket.receive_output(), {"type": "websocket.close", "code": 1009})
        await socket.disconnect()

    async def test_bad_internal_events_are_ignored(self):
        socket = self.socket()
        await socket.connect()
        try:
            with self.assertLogs("apps.vehicles.consumers", level="WARNING"):
                await get_channel_layer().group_send(VEHICLE_LOCATION_GROUP, {"type": "vehicle.location"})
                self.assertTrue(await socket.receive_nothing(timeout=.05))
        finally:
            await socket.disconnect()

    async def test_missing_channel_layer_is_refused(self):
        with self.settings(CHANNEL_LAYERS={}):
            socket = self.socket()
            self.assertEqual(await socket.connect(), (False, 1013))
            await socket.disconnect()

    async def test_group_join_failure_closes_cleanly(self):
        layer = get_channel_layer()
        socket = self.socket()
        with patch.object(layer, "group_add", side_effect=RedisConnectionError("offline")):
            with self.assertLogs("apps.vehicles.consumers", level="WARNING"):
                self.assertEqual(await socket.connect(), (False, 1013))
                await socket.disconnect()

    async def test_discard_failure_does_not_break_disconnect(self):
        layer = get_channel_layer()
        socket = self.socket()
        await socket.connect()
        with patch.object(layer, "group_discard", side_effect=RedisConnectionError("offline")):
            with self.assertLogs("apps.vehicles.consumers", level="WARNING"):
                await socket.disconnect()

    async def test_broker_read_failure_after_connect_closes_with_1013(self):
        fail = asyncio.Event()

        async def receive(channel):
            await fail.wait()
            raise RedisConnectionError("offline")

        layer = SimpleNamespace(new_channel=AsyncMock(return_value="test.vehicle"), receive=receive,
                                group_add=AsyncMock(), group_discard=AsyncMock())
        socket = self.socket()
        with patch("channels.consumer.get_channel_layer", return_value=layer):
            self.assertTrue((await socket.connect())[0])
            with self.assertLogs("apps.vehicles.consumers", level="WARNING"):
                fail.set()
                self.assertEqual(await socket.receive_output(), {"type": "websocket.close", "code": 1013})
                await socket.disconnect()
        layer.group_discard.assert_awaited_once()


@override_settings(CHANNEL_LAYERS=IN_MEMORY_CHANNEL_LAYERS)
class VehiclePublisherTests(SimpleTestCase):
    def setUp(self):
        self.enterContext(patch("channels.consumer.aclose_old_connections", new=AsyncMock()))
        self.enterContext(patch("channels.generic.websocket.aclose_old_connections", new=AsyncMock()))
        layer = get_channel_layer()
        self.addCleanup(async_to_sync(layer.flush))

    async def test_async_publisher_delivers_requested_event(self):
        socket = WebsocketCommunicator(VehicleLocationConsumer.as_asgi(), "/ws/vehicles/")
        socket.scope["user"] = User(name="Reader")
        await socket.connect()
        try:
            self.assertTrue(await send_vehicle_location(PAYLOAD))
            self.assertEqual(await socket.receive_json_from(), PAYLOAD)
        finally:
            await socket.disconnect()

    async def test_transient_broker_send_is_retried(self):
        layer = SimpleNamespace(group_send=AsyncMock(side_effect=[RedisConnectionError("offline"), None]))
        with patch("apps.vehicles.realtime.get_channel_layer", return_value=layer):
            self.assertTrue(await send_vehicle_location(PAYLOAD))
        self.assertEqual(layer.group_send.await_count, 2)

    async def test_persistent_broker_error_returns_failure_without_raising(self):
        layer = SimpleNamespace(group_send=AsyncMock(side_effect=RedisConnectionError("offline")))
        with patch("apps.vehicles.realtime.get_channel_layer", return_value=layer):
            with self.assertLogs("apps.vehicles.realtime", level="WARNING"):
                self.assertFalse(await send_vehicle_location(PAYLOAD))
        self.assertEqual(layer.group_send.await_count, 2)

    @override_settings(VEHICLE_WS_REDIS_TIMEOUT_SECONDS=.01)
    async def test_hung_broker_is_bounded(self):
        async def hung(*args):
            await asyncio.sleep(60)

        with patch("apps.vehicles.realtime.get_channel_layer", return_value=SimpleNamespace(group_send=hung)):
            with self.assertLogs("apps.vehicles.realtime", level="WARNING"):
                self.assertFalse(await asyncio.wait_for(send_vehicle_location(PAYLOAD), timeout=1))
