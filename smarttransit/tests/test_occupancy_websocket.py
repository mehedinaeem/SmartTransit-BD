"""Session/origin boundaries, read-only fanout, snapshots and timer cleanup."""
import asyncio
from unittest.mock import AsyncMock, patch

from asgiref.sync import async_to_sync
from channels.db import database_sync_to_async
from channels.layers import get_channel_layer
from channels.testing import WebsocketCommunicator
from django.conf import settings
from django.contrib.auth.models import AnonymousUser
from django.test import SimpleTestCase, TransactionTestCase, override_settings

from apps.accounts.models import User
from apps.occupancy.consumers import OccupancyConsumer
from apps.occupancy.realtime import OCCUPANCY_GROUP, send_seat_states, trip_group
from apps.occupancy.services.live_states import trip_snapshot
from tests.channel_layers import IN_MEMORY_CHANNEL_LAYERS
from tests.test_bookings import BookingFixtures

PAYLOAD = {'type': 'seat.state', 'vehicle_id': 'BUS-06', 'trip_id': '1', 'seat_id': 'A1',
           'physical_state': 'OCCUPIED', 'booking_state': 'FREE', 'final_state': 'OCCUPIED',
           'confidence': .96, 'revision': 2}
SNAPSHOT = {'type': 'seat.snapshot', 'vehicle_id': 'BUS-06', 'trip_id': '1',
            'selection_enabled': True, 'seats': [PAYLOAD]}


@override_settings(CHANNEL_LAYERS=IN_MEMORY_CHANNEL_LAYERS)
class OccupancyConsumerTests(SimpleTestCase):
    def setUp(self):
        self.enterContext(patch('channels.consumer.aclose_old_connections', new=AsyncMock()))
        self.enterContext(patch('channels.generic.websocket.aclose_old_connections', new=AsyncMock()))
        self.enterContext(patch('apps.occupancy.consumers.is_public_trip', new=AsyncMock(return_value=True)))
        self.snapshot = self.enterContext(patch('apps.occupancy.consumers.occupancy_snapshot', new=AsyncMock(return_value=SNAPSHOT)))
        self.global_refresh = self.enterContext(patch('apps.occupancy.consumers.refresh_global_states', new=AsyncMock()))
        self.addCleanup(async_to_sync(get_channel_layer().flush))

    def socket(self, query='', user=None):
        socket = WebsocketCommunicator(OccupancyConsumer.as_asgi(), '/ws/occupancy/' + query)
        socket.scope['user'] = User(name='Passenger') if user is None else user
        return socket

    async def test_roles_auth_and_ping(self):
        for user, expected in [(AnonymousUser(), (False, 4401)), (User(name='Disabled', is_active=False), (False, 4403))]:
            socket = self.socket(user=user)
            self.assertEqual(await socket.connect(), expected)
            await socket.disconnect()
        for role in User.Role:
            socket = self.socket(user=User(name='Reader', role=role))
            self.assertTrue((await socket.connect())[0])
            await socket.send_json_to({'type': 'ping'})
            self.assertEqual(await socket.receive_json_from(), {'type': 'pong'})
            await socket.disconnect()

    async def test_trip_scoped_snapshot_and_global_fanout(self):
        scoped, other, global_reader = self.socket('?trip_id=1'), self.socket('?trip_id=2'), self.socket()
        for socket in [scoped, other, global_reader]:
            self.assertTrue((await socket.connect())[0])
        self.global_refresh.assert_awaited_once()
        try:
            self.assertEqual(await scoped.receive_json_from(), SNAPSHOT)
            await other.receive_json_from()
            self.assertTrue(await send_seat_states([PAYLOAD]))
            self.assertEqual(await scoped.receive_json_from(), PAYLOAD)
            self.assertEqual(await global_reader.receive_json_from(), PAYLOAD)
            self.assertTrue(await other.receive_nothing(timeout=.05))
        finally:
            for socket in [scoped, other, global_reader]:
                await socket.disconnect()
        self.assertFalse(get_channel_layer().groups.get(trip_group(1)))

    async def test_clients_cannot_write_states_or_choose_groups(self):
        socket = self.socket()
        await socket.connect()
        try:
            for content in [PAYLOAD, {'type': 'subscribe', 'group': 'private'}]:
                await socket.send_json_to(content)
                self.assertEqual((await socket.receive_json_from())['code'], 'unsupported_message')
            await socket.send_to(text_data='{bad')
            self.assertEqual((await socket.receive_json_from())['code'], 'malformed_message')
        finally:
            await socket.disconnect()

    async def test_invalid_trip_queries_rejected_and_private_trip_hidden(self):
        for query in ['?trip_id=', '?trip_id=bad', '?trip_id=0', '?trip_id=-1', '?trip_id=1&trip_id=2', '?group=private']:
            socket = self.socket(query)
            self.assertEqual(await socket.connect(), (False, 4400))
            await socket.disconnect()
        with patch('apps.occupancy.consumers.is_public_trip', new=AsyncMock(return_value=False)):
            socket = self.socket('?trip_id=42')
            self.assertEqual(await socket.connect(), (False, 4404))
            await socket.disconnect()

    @override_settings(OCCUPANCY_WS_REFRESH_SECONDS=.03)
    async def test_periodic_snapshot_stops_on_disconnect(self):
        socket = self.socket('?trip_id=1')
        await socket.connect()
        self.assertEqual(await socket.receive_json_from(), SNAPSHOT)
        self.assertEqual(await socket.receive_json_from(), SNAPSHOT)
        await socket.disconnect()
        calls = self.snapshot.await_count
        await asyncio.sleep(.07)
        self.assertEqual(self.snapshot.await_count, calls)

    @override_settings(OCCUPANCY_WS_REFRESH_SECONDS=.02)
    async def test_lost_public_access_closes_connection(self):
        socket = self.socket('?trip_id=1')
        await socket.connect()
        await socket.receive_json_from()
        self.snapshot.return_value = None
        self.assertEqual(await socket.receive_output(), {'type': 'websocket.close', 'code': 4404})
        await socket.disconnect()

    async def test_internal_malformed_and_wrong_trip_events_are_ignored(self):
        socket = self.socket('?trip_id=1')
        await socket.connect()
        await socket.receive_json_from()
        try:
            for payload in [{}, {**PAYLOAD, 'trip_id': '99'}, {**PAYLOAD, 'final_state': 'SELECTED'}]:
                await get_channel_layer().group_send(trip_group(1), {'type': 'seat.state', 'payload': payload})
                self.assertTrue(await socket.receive_nothing(timeout=.03))
        finally:
            await socket.disconnect()


@override_settings(CHANNEL_LAYERS=IN_MEMORY_CHANNEL_LAYERS)
class OccupancyASGIIntegrationTests(BookingFixtures, TransactionTestCase):
    def setUp(self):
        self.make_fixtures()
        trip_snapshot(self.trip.pk)
        self.client.force_login(self.passenger)
        self.cookie = f'{settings.SESSION_COOKIE_NAME}={self.client.cookies[settings.SESSION_COOKIE_NAME].value}'.encode()

    def socket(self, *, authenticated=True, origin=b'http://localhost:8000'):
        from config.asgi import application
        headers = [(b'origin', origin)]
        if authenticated:
            headers.append((b'cookie', self.cookie))
        return WebsocketCommunicator(application, f'/ws/occupancy/?trip_id={self.trip.pk}', headers=headers)

    async def test_real_session_connects_and_committed_booking_streams_reserved(self):
        socket = self.socket()
        self.assertTrue((await socket.connect())[0])
        try:
            snapshot = await socket.receive_json_from()
            self.assertEqual(snapshot['seats'][0]['final_state'], 'AVAILABLE')
            response = await database_sync_to_async(self.book)()
            self.assertEqual(response.status_code, 201)
            event = await socket.receive_json_from()
            self.assertEqual(event['type'], 'seat.state')
            self.assertEqual(event['trip_id'], str(self.trip.pk))
            self.assertEqual(event['seat_id'], 'A1')
            self.assertEqual(event['final_state'], 'RESERVED')
        finally:
            await socket.disconnect()

    async def test_anonymous_cookie_and_foreign_origin_denied(self):
        socket = self.socket(authenticated=False)
        self.assertEqual(await socket.connect(), (False, 4401))
        await socket.disconnect()
        socket = self.socket(origin=b'https://untrusted.example')
        self.assertFalse((await socket.connect())[0])
        await socket.disconnect()
