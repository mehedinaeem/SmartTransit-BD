"""Commit timing, real ASGI session routing, and opt-in isolated Redis fanout."""
import os
import secrets
import uuid
from datetime import timedelta
from types import SimpleNamespace
from unittest import skipUnless
from unittest.mock import AsyncMock, patch

from channels.db import database_sync_to_async
from channels.layers import get_channel_layer
from channels.testing import WebsocketCommunicator
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from redis.exceptions import ConnectionError as RedisConnectionError
from rest_framework.test import APIClient

from apps.devices.models import Device
from apps.vehicles.api.serializers import VehicleLocationPacketSerializer
from apps.vehicles.ingestion import ingest_vehicle_location
from apps.vehicles.models import Vehicle, VehicleLocation
from tests.channel_layers import IN_MEMORY_CHANNEL_LAYERS


def make_tracker():
    vehicle = Vehicle.objects.create(vehicle_code="BUS-STREAM", registration_number="STREAM-01", capacity=40)
    device = Device.objects.create(vehicle=vehicle, device_identifier="GPS-STREAM", device_type="GPS_TRACKER")
    raw_key = secrets.token_urlsafe(32)
    device.set_key(raw_key)
    device.save(update_fields=["device_key_hash"])
    packet = {
        "vehicle_id": vehicle.vehicle_code, "latitude": 24.7441, "longitude": 90.4093,
        "speed": 32.5, "heading": 148.2, "satellites": 11, "hdop": .9,
        "gps_fix": True, "timestamp": (timezone.now() - timedelta(seconds=1)).isoformat(),
    }
    return vehicle, device, f"{device.key_id}.{raw_key}", packet


@override_settings(CHANNEL_LAYERS=IN_MEMORY_CHANNEL_LAYERS)
class VehicleBroadcastCommitTests(TestCase):
    def setUp(self):
        self.vehicle, self.device, self.credential, self.packet = make_tracker()
        serializer = VehicleLocationPacketSerializer(data=self.packet)
        serializer.is_valid(raise_exception=True)
        self.validated = serializer.validated_data

    def test_publication_waits_for_commit_and_has_exact_wire_fields(self):
        with patch("apps.vehicles.ingestion.publish_vehicle_location") as publish:
            with self.captureOnCommitCallbacks(execute=False) as callbacks:
                result = ingest_vehicle_location(self.device, self.validated, received_at=timezone.now())
                publish.assert_not_called()
            self.assertEqual(len(callbacks), 1)
            callbacks[0]()
            publish.assert_called_once()
            payload = publish.call_args.args[0]
            self.assertEqual(set(payload), {
                "type", "vehicle_id", "latitude", "longitude", "speed", "heading",
                "satellites", "hdop", "gps_fix", "timestamp", "received_at",
            })
            self.assertEqual(payload["type"], "vehicle.location")
            self.assertEqual(payload["vehicle_id"], self.vehicle.vehicle_code)
            self.assertEqual(payload["latitude"], 24.7441)
            self.assertEqual(payload["longitude"], 90.4093)
            self.assertEqual(payload["speed"], 32.5)
            self.assertEqual(payload["heading"], 148.2)
            self.assertEqual(payload["satellites"], 11)
            self.assertEqual(payload["hdop"], .9)
            self.assertTrue(payload["gps_fix"])
            self.assertTrue(payload["timestamp"].endswith("Z"))
            self.assertEqual(payload["received_at"], result.location.received_at.isoformat().replace("+00:00", "Z"))

    def test_outer_transaction_rollback_discards_the_event(self):
        with patch("apps.vehicles.ingestion.publish_vehicle_location") as publish:
            with self.captureOnCommitCallbacks(execute=True) as callbacks:
                with self.assertRaises(RuntimeError), transaction.atomic():
                    ingest_vehicle_location(self.device, self.validated, received_at=timezone.now())
                    raise RuntimeError("rollback")
            self.assertEqual(callbacks, [])
            publish.assert_not_called()
        self.assertEqual(VehicleLocation.objects.count(), 0)

    def test_exact_retry_does_not_schedule_another_event(self):
        with patch("apps.vehicles.ingestion.publish_vehicle_location") as publish:
            with self.captureOnCommitCallbacks(execute=True):
                ingest_vehicle_location(self.device, self.validated, received_at=timezone.now())
            with self.captureOnCommitCallbacks(execute=True) as callbacks:
                result = ingest_vehicle_location(self.device, self.validated, received_at=timezone.now())
            self.assertTrue(result.duplicate)
            self.assertEqual(callbacks, [])
            publish.assert_called_once()

    def test_redis_failure_preserves_gps_acknowledgement_and_database_write(self):
        layer = SimpleNamespace(group_send=AsyncMock(side_effect=RedisConnectionError("offline")))
        with patch("apps.vehicles.realtime.get_channel_layer", return_value=layer):
            with self.assertLogs("apps.vehicles.realtime", level="WARNING"):
                with self.captureOnCommitCallbacks(execute=True):
                    response = APIClient().post(reverse("vehicles:location-ingest"), self.packet,
                                               format="json", HTTP_X_DEVICE_KEY=self.credential)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(VehicleLocation.objects.count(), 1)
        self.device.refresh_from_db()
        self.assertIsNotNone(self.device.last_seen)


@override_settings(CHANNEL_LAYERS=IN_MEMORY_CHANNEL_LAYERS)
class VehicleStreamIntegrationTests(TransactionTestCase):
    def setUp(self):
        self.vehicle, self.device, self.credential, self.packet = make_tracker()
        self.user = get_user_model().objects.create_user(email="stream@example.com", name="Stream Reader")
        self.client.force_login(self.user)
        self.cookie = f"{settings.SESSION_COOKIE_NAME}={self.client.cookies[settings.SESSION_COOKIE_NAME].value}".encode()

    def socket(self, *, authenticated=True, origin=b"http://localhost:8000"):
        from config.asgi import application

        headers = [(b"origin", origin)]
        if authenticated:
            headers.append((b"cookie", self.cookie))
        return WebsocketCommunicator(application, "/ws/vehicles/", headers=headers)

    async def cleanup(self, *sockets):
        for socket in sockets:
            await socket.disconnect()
        close_pools = getattr(get_channel_layer(), "close_pools", None)
        if close_pools:
            await close_pools()

    async def test_real_session_and_committed_hardware_post_reach_two_clients(self):
        first, second = self.socket(), self.socket()
        try:
            self.assertTrue((await first.connect())[0])
            self.assertTrue((await second.connect())[0])

            def post():
                return APIClient().post(reverse("vehicles:location-ingest"), self.packet,
                                        format="json", HTTP_X_DEVICE_KEY=self.credential)

            response = await database_sync_to_async(post)()
            self.assertEqual(response.status_code, 201, response.data)
            event = await first.receive_json_from(timeout=3)
            self.assertEqual(await second.receive_json_from(timeout=3), event)
            self.assertEqual(event["type"], "vehicle.location")
            self.assertEqual(event["vehicle_id"], self.vehicle.vehicle_code)
            self.assertEqual(event["timestamp"], response.json()["location"]["gps_timestamp"])
            self.assertEqual(event["received_at"], response.json()["location"]["received_at"])
            self.assertEqual(event["speed"], 32.5)
            self.assertNotIn("device_key_hash", event)

            retry = await database_sync_to_async(post)()
            self.assertEqual(retry.status_code, 200)
            self.assertTrue(await first.receive_nothing(timeout=.1))
        finally:
            await self.cleanup(first, second)

    async def test_real_asgi_rejects_anonymous_sessions(self):
        socket = self.socket(authenticated=False)
        try:
            self.assertEqual(await socket.connect(), (False, 4401))
        finally:
            await self.cleanup(socket)

    async def test_untrusted_origin_is_rejected_before_session_access(self):
        socket = self.socket(origin=b"https://untrusted.invalid")
        try:
            self.assertFalse((await socket.connect())[0])
        finally:
            await self.cleanup(socket)


# Explicit opt-in keeps normal tests independent of Redis availability. Each run
# uses a fresh Redis prefix, so fixture vehicles never reach the live fleet group.
@skipUnless(os.environ.get("SMARTTRANSIT_TEST_REDIS") == "1", "Set SMARTTRANSIT_TEST_REDIS=1 for isolated real-Redis integration tests.")
@override_settings(CHANNEL_LAYERS={
    "default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        "CONFIG": {"hosts": [settings.CHANNEL_REDIS_URL],
                   "prefix": "smarttransit-test-" + uuid.uuid4().hex, "expiry": 60, "group_expiry": 60},
    },
})
class RedisVehicleStreamIntegrationTests(VehicleStreamIntegrationTests):
    pass
