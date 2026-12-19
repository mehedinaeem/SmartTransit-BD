"""GNSS validation and freshness policy tests without database access."""
import os
import uuid
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.gis.geos import Point
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.test import SimpleTestCase, override_settings
from django.utils import timezone

from apps.devices.models import Device
from apps.devices.services import mark_device_seen
from apps.vehicles.models import VehicleLocation
from apps.vehicles.services import get_latest_vehicle_location, is_gps_stale
from config.settings.environment import env_int


@override_settings(GPS_STALE_AFTER_SECONDS=120, GPS_FUTURE_TOLERANCE_SECONDS=30)
class GPSValidationTests(SimpleTestCase):
    def setUp(self):
        self.now = timezone.now()

    def sample(self, **overrides):
        fields = {
            "vehicle_id": uuid.uuid4(), "location": Point(90.4093, 24.7441, srid=4326),
            "speed_kmh": Decimal("32.50"), "heading": Decimal("148.20"),
            "gps_fix": True, "gps_timestamp": self.now,
        }
        return VehicleLocation(**(fields | overrides))

    def test_uuid_and_receipt_time_are_server_defaults_separate_from_gnss(self):
        captured = self.now - timedelta(hours=1)
        one, two = self.sample(gps_timestamp=captured), self.sample()
        self.assertIsInstance(one.pk, uuid.UUID)
        self.assertNotEqual(one.pk, two.pk)
        self.assertEqual(one.gps_timestamp, captured)
        self.assertGreaterEqual(one.received_at, self.now)
        self.assertIsNone(one.satellites)
        self.assertIsNone(one.hdop)

    def test_optional_quality_values_can_be_missing(self):
        self.sample().full_clean(exclude=["vehicle"], validate_unique=False, validate_constraints=False)

    def test_invalid_measurements_fail_model_validation(self):
        for fields in (
            {"speed_kmh": Decimal("-1")}, {"speed_kmh": Decimal("NaN")},
            {"heading": Decimal("360")}, {"heading": Decimal("-1")},
            {"satellites": -1}, {"hdop": Decimal("-0.1")}, {"hdop": Decimal("Infinity")},
            {"location": Point(90, 91)},
        ):
            with self.subTest(fields=fields), self.assertRaises(ValidationError):
                self.sample(**fields).full_clean(exclude=["vehicle"], validate_unique=False, validate_constraints=False)

    def test_naive_gnss_and_receipt_times_are_rejected(self):
        for name in ("gps_timestamp", "received_at"):
            with self.subTest(field=name), self.assertRaises(ValidationError):
                self.sample(**{name: self.now.replace(tzinfo=None)}).full_clean(
                    exclude=["vehicle"], validate_unique=False, validate_constraints=False,
                )

    def test_freshness_threshold_is_inclusive(self):
        self.assertFalse(is_gps_stale(self.sample(gps_timestamp=self.now - timedelta(seconds=119)), at=self.now))
        self.assertTrue(is_gps_stale(self.sample(gps_timestamp=self.now - timedelta(seconds=120)), at=self.now))

    def test_fresh_upload_does_not_make_old_capture_fresh(self):
        delayed = self.sample(gps_timestamp=self.now - timedelta(hours=1), received_at=self.now)
        self.assertTrue(is_gps_stale(delayed, at=self.now))

    def test_missing_sample_capture_or_fix_is_stale(self):
        self.assertTrue(is_gps_stale(None, at=self.now))
        self.assertTrue(is_gps_stale(self.sample(gps_fix=False), at=self.now))
        self.assertTrue(is_gps_stale(self.sample(gps_timestamp=None), at=self.now))

    def test_future_clock_tolerance_is_bounded(self):
        self.assertFalse(is_gps_stale(self.sample(gps_timestamp=self.now + timedelta(seconds=30)), at=self.now))
        self.assertTrue(is_gps_stale(self.sample(gps_timestamp=self.now + timedelta(seconds=31)), at=self.now))

    def test_custom_staleness_window(self):
        sample = self.sample(gps_timestamp=self.now - timedelta(seconds=10))
        self.assertTrue(is_gps_stale(sample, at=self.now, stale_after=timedelta(seconds=5)))
        self.assertFalse(is_gps_stale(sample, at=self.now, stale_after=timedelta(seconds=20)))
        with self.assertRaises(ValueError):
            is_gps_stale(sample, stale_after=timedelta(0))

    def test_service_reference_times_must_be_aware(self):
        naive = self.now.replace(tzinfo=None)
        with self.assertRaises(ValueError):
            is_gps_stale(self.sample(), at=naive)
        with self.assertRaises(ValueError):
            get_latest_vehicle_location(uuid.uuid4(), at=naive)
        with self.assertRaises(ValueError):
            mark_device_seen(Device(pk=1), seen_at=naive)
        with self.assertRaises(ValueError):
            mark_device_seen(Device())

    def test_timing_environment_values_are_validated(self):
        for value in ("invalid", "-1", "0"):
            with self.subTest(value=value), patch.dict(os.environ, {"TEST_GPS_SECONDS": value}):
                with self.assertRaises(ImproperlyConfigured):
                    env_int("TEST_GPS_SECONDS", 120, minimum=1)
        with patch.dict(os.environ, {"TEST_GPS_SECONDS": "60"}):
            self.assertEqual(env_int("TEST_GPS_SECONDS", 120, minimum=1), 60)
