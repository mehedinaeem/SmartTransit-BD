"""GPS history and last-seen integration tests require PostgreSQL/PostGIS."""
import uuid
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.gis.db.models.functions import Distance
from django.contrib.gis.geos import Point
from django.contrib.gis.measure import D
from django.db import IntegrityError, connection, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.devices.models import Device
from apps.devices.services import get_device_last_seen, mark_device_seen
from apps.vehicles.models import Vehicle, VehicleLocation
from apps.vehicles.services import get_latest_vehicle_location, is_gps_stale


@override_settings(GPS_STALE_AFTER_SECONDS=120, GPS_FUTURE_TOLERANCE_SECONDS=30)
class GPSPersistenceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.vehicle = Vehicle.objects.create(vehicle_code="BUS-06", registration_number="GPS-TEST-06", capacity=40)
        cls.other_vehicle = Vehicle.objects.create(vehicle_code="BUS-07", registration_number="GPS-TEST-07", capacity=40)
        cls.device = Device.objects.create(vehicle=cls.vehicle, device_identifier="GPS-06", device_type="GPS_TRACKER")

    def setUp(self):
        self.now = timezone.now()

    def sample(self, **overrides):
        fields = {
            "vehicle": self.vehicle, "location": Point(90.4093, 24.7441, srid=4326),
            "speed_kmh": Decimal("32.50"), "heading": Decimal("148.20"), "gps_fix": True,
            "gps_timestamp": self.now - timedelta(seconds=10), "received_at": self.now,
        }
        return VehicleLocation.objects.create(**(fields | overrides))

    def test_capture_and_receipt_times_survive_round_trip(self):
        captured = self.now - timedelta(hours=1)
        sample = self.sample(gps_timestamp=captured)
        sample.refresh_from_db()
        self.assertEqual(sample.gps_timestamp, captured)
        self.assertEqual(sample.received_at, self.now)
        self.assertEqual(sample.location.srid, 4326)
        self.assertIsNone(sample.hdop)
        self.assertIsNone(sample.satellites)
        self.assertEqual(sample.speed_kmh, Decimal("32.50"))

    def test_latest_is_one_query_and_not_latest_arrival_order(self):
        newest = self.sample(received_at=self.now - timedelta(seconds=5))
        self.sample(gps_timestamp=self.now - timedelta(hours=1), received_at=self.now)
        self.sample(vehicle=self.other_vehicle, gps_timestamp=self.now)
        with self.assertNumQueries(1):
            latest = get_latest_vehicle_location(self.vehicle, at=self.now)
        self.assertEqual(latest.pk, newest.pk)

    def test_equal_gnss_times_use_receipt_then_uuid(self):
        self.sample(id=uuid.UUID(int=1), received_at=self.now - timedelta(seconds=1))
        self.sample(id=uuid.UUID(int=2))
        tied = self.sample(id=uuid.UUID(int=3))
        self.assertEqual(get_latest_vehicle_location(self.vehicle.pk, at=self.now).pk, tied.pk)

    def test_invalid_fix_is_diagnostic_only_by_default(self):
        good = self.sample()
        no_fix = self.sample(gps_timestamp=self.now, gps_fix=False)
        self.assertEqual(get_latest_vehicle_location(self.vehicle, at=self.now).pk, good.pk)
        self.assertEqual(get_latest_vehicle_location(self.vehicle, require_fix=False, at=self.now).pk, no_fix.pk)
        self.assertTrue(is_gps_stale(no_fix, at=self.now))

    def test_future_capture_and_not_yet_received_packets_are_excluded(self):
        good = self.sample()
        self.sample(gps_timestamp=self.now + timedelta(seconds=31))
        self.sample(gps_timestamp=self.now, received_at=self.now + timedelta(seconds=1))
        self.assertEqual(get_latest_vehicle_location(self.vehicle, at=self.now).pk, good.pk)

    def test_no_sample_or_no_valid_fix_returns_none(self):
        self.assertIsNone(get_latest_vehicle_location(self.vehicle, at=self.now))
        self.sample(gps_fix=False)
        self.assertIsNone(get_latest_vehicle_location(self.vehicle, at=self.now))

    def test_database_rejects_invalid_measurements(self):
        for values in (
            {"speed_kmh": -1},
            {"heading": 360}, {"heading": -1}, {"satellites": -1},
            {"hdop": -1},
        ):
            with self.subTest(values=values), self.assertRaises(IntegrityError), transaction.atomic():
                self.sample(**values)

    def test_database_checks_reject_nan_when_orm_conversion_is_bypassed(self):
        # DecimalField already rejects NaN before SQL; raw updates prove that
        # PostgreSQL's numeric checks also protect writes outside the ORM.
        sample = self.sample()
        quote = connection.ops.quote_name
        for field in ("speed_kmh", "hdop"):
            with self.subTest(field=field), self.assertRaises(IntegrityError), transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(
                        f"UPDATE {quote(VehicleLocation._meta.db_table)} SET {quote(field)} = %s WHERE id = %s",
                        [Decimal("NaN"), sample.pk],
                    )

    def test_postgis_radius_and_distance_queries(self):
        sample = self.sample()
        self.sample(vehicle=self.other_vehicle, location=Point(91, 25, srid=4326))
        origin = Point(90.4103, 24.7441, srid=4326)
        nearby = list(VehicleLocation.objects.filter(location__dwithin=(origin, D(km=1))).annotate(distance=Distance("location", origin)))
        self.assertEqual([row.pk for row in nearby], [sample.pk])
        self.assertGreater(nearby[0].distance.m, 90)
        self.assertLess(nearby[0].distance.m, 120)

    def test_location_history_protects_vehicle(self):
        self.sample()
        with self.assertRaises(ProtectedError):
            self.vehicle.delete()

    def test_device_last_seen_advances_monotonically(self):
        self.assertIsNone(get_device_last_seen(self.device))
        self.assertTrue(mark_device_seen(self.device, seen_at=self.now))
        self.assertEqual(self.device.last_seen, self.now)
        self.assertFalse(mark_device_seen(self.device.pk, seen_at=self.now - timedelta(minutes=1)))
        self.assertFalse(mark_device_seen(self.device.pk, seen_at=self.now))
        later = self.now + timedelta(seconds=1)
        self.assertTrue(mark_device_seen(self.device.pk, seen_at=later))
        self.assertEqual(get_device_last_seen(self.device), later)

    def test_device_last_seen_defaults_to_server_now_and_refuses_inactive_devices(self):
        with patch("apps.devices.services.timezone.now", return_value=self.now):
            self.assertTrue(mark_device_seen(self.device))
        self.device.active = False
        self.device.save(update_fields=["active"])
        self.assertFalse(mark_device_seen(self.device, seen_at=self.now + timedelta(seconds=1)))
        self.assertEqual(get_device_last_seen(self.device), self.now)

    def test_last_seen_and_gnss_freshness_are_independent(self):
        delayed = self.sample(gps_timestamp=self.now - timedelta(hours=1))
        mark_device_seen(self.device, seen_at=delayed.received_at)
        self.assertEqual(get_device_last_seen(self.device), self.now)
        self.assertTrue(is_gps_stale(delayed, at=self.now))

    def test_unknown_device_last_seen_raises(self):
        with self.assertRaises(Device.DoesNotExist):
            get_device_last_seen(999999)
