"""Hardware-only authentication and GNSS ingestion against PostgreSQL/PostGIS."""
import secrets
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta, timezone as dt_timezone
from io import StringIO
from threading import Barrier
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import IntegrityError, close_old_connections, transaction
from django.test import TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.test import APIClient, APITestCase

from apps.devices.models import Device
from apps.vehicles.api.serializers import VehicleLocationPacketSerializer
from apps.vehicles.ingestion import ingest_vehicle_location
from apps.vehicles.models import Vehicle, VehicleLocation
from apps.vehicles.services import get_latest_vehicle_location, is_gps_stale
from tests.channel_layers import IN_MEMORY_CHANNEL_LAYERS


@override_settings(GPS_MAX_PACKET_AGE_SECONDS=300, GPS_FUTURE_TOLERANCE_SECONDS=30, CHANNEL_LAYERS=IN_MEMORY_CHANNEL_LAYERS)
class GPSIngestionTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.vehicle = Vehicle.objects.create(vehicle_code="BUS-06", registration_number="INGEST-06", capacity=40)
        cls.other_vehicle = Vehicle.objects.create(vehicle_code="BUS-12", registration_number="INGEST-12", capacity=40)
        cls.device = Device.objects.create(vehicle=cls.vehicle, device_identifier="ESP32-06", device_type="GPS_TRACKER")
        cls.raw_key = secrets.token_urlsafe(32)
        cls.device.set_key(cls.raw_key)
        cls.device.save(update_fields=["device_key_hash"])
        cls.credential = f"{cls.device.key_id}.{cls.raw_key}"

    def setUp(self):
        self.url = reverse("vehicles:location-ingest")
        self.received = timezone.now()
        self.captured = self.received - timedelta(seconds=5)
        self.packet = {
            "vehicle_id": "BUS-06", "latitude": 24.7441, "longitude": 90.4093,
            "speed": 32.5, "heading": 148.2, "satellites": 11, "hdop": 0.9,
            "gps_fix": True, "timestamp": self.captured.isoformat().replace("+00:00", "Z"),
        }

    def post_packet(self, *, credential=None, received_at=None, **overrides):
        with patch("apps.vehicles.api.views.timezone.now", return_value=received_at or self.received):
            return self.client.post(self.url, self.packet | overrides, format="json", HTTP_X_DEVICE_KEY=credential or self.credential)

    def assert_rejected(self, response, status, code=None):
        self.assertEqual(response.status_code, status, response.data)
        self.assertFalse(response.json()["success"])
        if code:
            self.assertEqual(response.json()["error"]["code"], code)
        self.assertEqual(VehicleLocation.objects.count(), 0)
        self.device.refresh_from_db()
        self.assertIsNone(self.device.last_seen)

    def test_valid_packet_persists_point_and_separate_timestamps(self):
        response = self.post_packet()
        self.assertEqual(response.status_code, 201, response.data)
        body = response.json()
        location = VehicleLocation.objects.get()
        self.assertTrue(body["success"])
        self.assertFalse(body["duplicate"])
        self.assertEqual(body["vehicle_id"], "BUS-06")
        self.assertEqual(body["location"]["id"], str(location.pk))
        self.assertEqual(location.vehicle_id, self.vehicle.pk)
        self.assertEqual(location.device_id, self.device.pk)
        self.assertEqual(location.location.srid, 4326)
        self.assertEqual(location.location.x, 90.4093)
        self.assertEqual(location.location.y, 24.7441)
        self.assertEqual(location.gps_timestamp, self.captured)
        self.assertEqual(location.received_at, self.received)
        self.assertEqual(parse_datetime(body["received_at"]), self.received)
        self.assertEqual(body["location"]["speed_kmh"], 32.5)
        self.assertEqual(body["location"]["satellites"], 11)
        self.assertEqual(body["location"]["hdop"], 0.9)
        self.device.refresh_from_db()
        self.assertEqual(self.device.last_seen, self.received)
        self.assertNotIn(self.raw_key, response.content.decode())
        self.assertNotIn("device_key_hash", response.content.decode())
        self.assertIn("no-store", response["Cache-Control"])

    def test_wrong_device_key(self):
        self.assert_rejected(self.post_packet(credential=f"{self.device.key_id}.{secrets.token_urlsafe(32)}"), 401, "authentication_failed")

    def test_missing_device_key_and_raw_secret_without_selector_are_rejected(self):
        response = self.client.post(self.url, self.packet, format="json")
        self.assert_rejected(response, 401, "not_authenticated")
        self.assertIn("WWW-Authenticate", response)
        self.assert_rejected(self.post_packet(credential=self.raw_key), 401)

    def test_malformed_or_unknown_device_selectors_fail_cleanly(self):
        for credential in ("invalid", f"{uuid.uuid4()}.{self.raw_key}", "x" * 600):
            with self.subTest(format=len(credential)):
                self.assert_rejected(self.post_packet(credential=credential), 401)

    def test_unknown_vehicle(self):
        self.assert_rejected(self.post_packet(vehicle_id="BUS-UNKNOWN"), 404, "not_found")

    def test_key_cannot_submit_for_another_vehicle(self):
        self.assert_rejected(self.post_packet(vehicle_id="BUS-12"), 403, "permission_denied")

    def test_inactive_device_is_rejected(self):
        self.device.active = False
        self.device.save(update_fields=["active"])
        self.assert_rejected(self.post_packet(), 401)

    def test_inactive_vehicle_is_rejected(self):
        self.vehicle.active = False
        self.vehicle.save(update_fields=["active"])
        self.assert_rejected(self.post_packet(), 403)

    def test_raspberry_pi_key_cannot_submit_gps(self):
        self.device.device_type = Device.DeviceType.RASPBERRY_PI
        self.device.save(update_fields=["device_type"])
        self.assert_rejected(self.post_packet(), 403)

    def test_invalid_coordinates(self):
        for values in ({"latitude": 91}, {"latitude": -91}, {"longitude": 181}, {"longitude": -181}, {"latitude": "NaN"}, {"longitude": "Infinity"}, {"latitude": True}):
            with self.subTest(values=values):
                self.assert_rejected(self.post_packet(**values), 400, "invalid_packet")

    def test_invalid_measurements(self):
        for values in ({"speed": -1}, {"speed": "NaN"}, {"heading": 360}, {"heading": -1}, {"satellites": -1}, {"satellites": True}, {"hdop": -1}):
            with self.subTest(values=values):
                self.assert_rejected(self.post_packet(**values), 400, "invalid_packet")

    def test_gps_fix_must_be_a_true_json_boolean(self):
        for value in (False, "true", "false", 1, None):
            with self.subTest(value=value):
                self.assert_rejected(self.post_packet(gps_fix=value), 400, "invalid_packet")

    def test_naive_invalid_and_missing_timestamps_are_rejected(self):
        for value in (self.captured.replace(tzinfo=None).isoformat(), "invalid", None):
            with self.subTest(value=value):
                self.assert_rejected(self.post_packet(timestamp=value), 400)
        del self.packet["timestamp"]
        self.assert_rejected(self.post_packet(), 400)

    def test_stale_timestamp(self):
        timestamp = (self.received - timedelta(seconds=300)).isoformat()
        self.assert_rejected(self.post_packet(timestamp=timestamp), 400, "stale_packet")

    def test_future_timestamp(self):
        timestamp = (self.received + timedelta(seconds=31)).isoformat()
        self.assert_rejected(self.post_packet(timestamp=timestamp), 400, "future_timestamp")

    def test_future_tolerance_boundary_is_accepted(self):
        response = self.post_packet(timestamp=(self.received + timedelta(seconds=30)).isoformat())
        self.assertEqual(response.status_code, 201, response.data)

    def test_duplicate_packet_is_idempotent_and_keeps_original_receipt(self):
        first = self.post_packet()
        later = self.received + timedelta(seconds=10)
        second = self.post_packet(received_at=later)
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 200, second.data)
        self.assertTrue(second.json()["duplicate"])
        self.assertEqual(first.json()["location"], second.json()["location"])
        self.assertEqual(parse_datetime(second.json()["received_at"]), later)
        self.assertEqual(VehicleLocation.objects.count(), 1)
        self.assertEqual(VehicleLocation.objects.get().received_at, self.received)
        self.device.refresh_from_db()
        self.assertEqual(self.device.last_seen, later)

    def test_known_retry_is_acknowledged_after_age_window_without_refreshing_gps(self):
        self.post_packet()
        later = self.received + timedelta(minutes=10)
        response = self.post_packet(received_at=later)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(is_gps_stale(VehicleLocation.objects.get(), at=later))
        self.assertEqual(VehicleLocation.objects.get().received_at, self.received)

    def test_duplicate_timestamp_with_changed_data_is_a_conflict(self):
        self.post_packet()
        response = self.post_packet(latitude=24.75, received_at=self.received + timedelta(seconds=1))
        self.assertEqual(response.status_code, 409, response.data)
        self.assertEqual(response.json()["error"]["code"], "duplicate_packet_conflict")
        self.assertEqual(VehicleLocation.objects.count(), 1)
        self.assertEqual(VehicleLocation.objects.get().location.y, 24.7441)
        self.device.refresh_from_db()
        self.assertEqual(self.device.last_seen, self.received)

    def test_database_enforces_device_capture_uniqueness(self):
        self.post_packet()
        location = VehicleLocation.objects.get()
        location.pk = uuid.uuid4()
        with self.assertRaises(IntegrityError), transaction.atomic():
            location.save(force_insert=True)

    def test_separate_trackers_can_report_at_the_same_capture_time(self):
        self.post_packet()
        device = Device.objects.create(vehicle=self.vehicle, device_identifier="GPS-BACKUP", device_type="GPS_TRACKER")
        raw_key = secrets.token_urlsafe(32)
        device.set_key(raw_key)
        device.save(update_fields=["device_key_hash"])
        response = self.post_packet(credential=f"{device.key_id}.{raw_key}")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(VehicleLocation.objects.count(), 2)

    def test_late_but_accepted_packet_does_not_replace_newer_capture(self):
        first = self.post_packet()
        response = self.post_packet(timestamp=(self.received - timedelta(seconds=60)).isoformat(), received_at=self.received + timedelta(seconds=1))
        self.assertEqual(response.status_code, 201, response.data)
        latest = get_latest_vehicle_location(self.vehicle, at=self.received + timedelta(seconds=1))
        self.assertEqual(str(latest.pk), first.json()["location"]["id"])

    def test_equivalent_offsets_and_case_insensitive_vehicle_codes(self):
        offset_time = self.captured.astimezone(dt_timezone(timedelta(hours=6))).isoformat()
        response = self.post_packet(vehicle_id="bus-06", timestamp=offset_time)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.json()["vehicle_id"], "BUS-06")
        self.assertEqual(VehicleLocation.objects.get().gps_timestamp, self.captured)

    def test_optional_quality_fields_can_be_omitted(self):
        del self.packet["satellites"]
        del self.packet["hdop"]
        response = self.post_packet()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertIsNone(response.json()["location"]["satellites"])
        self.assertIsNone(response.json()["location"]["hdop"])

    def test_client_cannot_supply_server_owned_fields(self):
        for values in ({"received_at": self.received.isoformat()}, {"device_id": self.device.pk}):
            with self.subTest(field=list(values)):
                response = self.client.post(self.url, self.packet | values, format="json", HTTP_X_DEVICE_KEY=self.credential)
                self.assert_rejected(response, 400, "invalid_packet")

    def test_browser_sessions_do_not_authenticate_hardware(self):
        user = get_user_model().objects.create_superuser(email="api-browser@example.com", name="Browser Admin", password=secrets.token_urlsafe(32))
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(user)
        response = client.post(self.url, self.packet, format="json")
        self.assert_rejected(response, 401)
        response = client.post(self.url, self.packet, format="json", HTTP_X_DEVICE_KEY=self.credential)
        self.assertEqual(response.status_code, 201, response.data)

    def test_rotated_key_revokes_old_credential(self):
        new_key = secrets.token_urlsafe(32)
        self.device.set_key(new_key)
        self.device.save(update_fields=["device_key_hash"])
        self.assert_rejected(self.post_packet(), 401)
        self.assertEqual(self.post_packet(credential=f"{self.device.key_id}.{new_key}").status_code, 201)

    def test_assignment_and_key_are_rechecked_inside_transaction(self):
        serializer = VehicleLocationPacketSerializer(data=self.packet)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        snapshot = Device.objects.get(pk=self.device.pk)
        self.device.set_key(secrets.token_urlsafe(32))
        self.device.save(update_fields=["device_key_hash"])
        from rest_framework.exceptions import AuthenticationFailed
        with self.assertRaises(AuthenticationFailed):
            ingest_vehicle_location(snapshot, serializer.validated_data, received_at=self.received)
        self.assertEqual(VehicleLocation.objects.count(), 0)

    def test_reassignment_after_authentication_is_rejected(self):
        serializer = VehicleLocationPacketSerializer(data=self.packet)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        snapshot = Device.objects.get(pk=self.device.pk)
        self.device.vehicle = self.other_vehicle
        self.device.save(update_fields=["vehicle"])
        from rest_framework.exceptions import PermissionDenied
        with self.assertRaises(PermissionDenied):
            ingest_vehicle_location(snapshot, serializer.validated_data, received_at=self.received)
        self.assertEqual(VehicleLocation.objects.count(), 0)

    def test_location_and_last_seen_roll_back_together(self):
        with patch("apps.vehicles.ingestion.mark_device_seen", side_effect=RuntimeError("test rollback")):
            with self.assertLogs("django.request", level="ERROR"), self.assertRaises(RuntimeError):
                self.post_packet()
        self.assertEqual(VehicleLocation.objects.count(), 0)
        self.device.refresh_from_db()
        self.assertIsNone(self.device.last_seen)

    def test_malformed_json_and_wrong_content_type_fail_cleanly(self):
        response = self.client.post(self.url, "{bad-json", content_type="application/json", HTTP_X_DEVICE_KEY=self.credential)
        self.assert_rejected(response, 400, "parse_error")
        response = self.client.post(self.url, "vehicle_id=BUS-06", content_type="application/x-www-form-urlencoded", HTTP_X_DEVICE_KEY=self.credential)
        self.assert_rejected(response, 415, "unsupported_media_type")

    def test_provisioning_command_hashes_and_rotates_without_activating(self):
        output = StringIO()
        call_command("rotate_device_key", self.device.device_identifier, stdout=output)
        credential = output.getvalue().strip()
        key_id, raw_key = credential.split(".", 1)
        self.device.refresh_from_db()
        self.assertEqual(key_id, str(self.device.key_id))
        self.assertTrue(self.device.check_key(raw_key))
        self.assertNotEqual(self.device.device_key_hash, raw_key)
        self.assert_rejected(self.post_packet(), 401)
        self.assertEqual(self.post_packet(credential=credential).status_code, 201)

    def test_provisioning_does_not_enable_a_disabled_device(self):
        self.device.active = False
        self.device.save(update_fields=["active"])
        output = StringIO()
        call_command("rotate_device_key", self.device.device_identifier, stdout=output)
        self.device.refresh_from_db()
        self.assertFalse(self.device.active)
        self.assert_rejected(self.post_packet(credential=output.getvalue().strip()), 401)

    def test_schema_declares_header_key_not_session_auth(self):
        schema = self.client.get(reverse("schema"), {"format": "json"}).json()
        operation = schema["paths"][self.url]["post"]
        self.assertEqual(operation["security"], [{"DeviceKeyAuth": []}])
        scheme = schema["components"]["securitySchemes"]["DeviceKeyAuth"]
        self.assertEqual((scheme["type"], scheme["in"], scheme["name"]), ("apiKey", "header", "X-Device-Key"))


@override_settings(CHANNEL_LAYERS=IN_MEMORY_CHANNEL_LAYERS)
class ConcurrentGPSIngestionTests(TransactionTestCase):
    def test_simultaneous_retries_create_one_location(self):
        vehicle = Vehicle.objects.create(vehicle_code="BUS-RACE", registration_number="INGEST-RACE", capacity=40)
        device = Device.objects.create(vehicle=vehicle, device_identifier="GPS-RACE", device_type="GPS_TRACKER")
        raw_key = secrets.token_urlsafe(32)
        device.set_key(raw_key)
        device.save(update_fields=["device_key_hash"])
        credential = f"{device.key_id}.{raw_key}"
        packet = {
            "vehicle_id": vehicle.vehicle_code, "latitude": 24.7441, "longitude": 90.4093,
            "speed": 32.5, "heading": 148.2, "gps_fix": True, "timestamp": timezone.now().isoformat(),
        }
        barrier = Barrier(2)

        def submit():
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                response = APIClient().post(reverse("vehicles:location-ingest"), packet, format="json", HTTP_X_DEVICE_KEY=credential)
                return response.status_code
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = list(pool.map(lambda _: submit(), range(2)))
        self.assertEqual(sorted(statuses), [200, 201])
        self.assertEqual(VehicleLocation.objects.count(), 1)
