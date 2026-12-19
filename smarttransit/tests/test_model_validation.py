"""Model boundary validation that does not require a database connection."""
import secrets
import uuid

from django.contrib.auth.hashers import is_password_usable
from django.contrib.gis.geos import LineString, Point
from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from apps.devices.models import Device
from apps.routes.models import Route, Stop
from apps.routes.validators import validate_wgs84_point
from apps.vehicles.models import Seat, Vehicle


class ModelValidationTests(SimpleTestCase):
    def test_vehicle_uuid_is_generated_independently(self):
        one, two = Vehicle(), Vehicle()
        self.assertIsInstance(one.pk, uuid.UUID)
        self.assertNotEqual(one.pk, two.pk)

    def test_vehicle_rejects_zero_capacity_and_unknown_status(self):
        fields = {"vehicle_code": "BUS-06", "registration_number": "TEST-06", "capacity": 40}
        for overrides in ({"capacity": 0}, {"status": "UNKNOWN"}):
            with self.subTest(overrides=overrides), self.assertRaises(ValidationError):
                Vehicle(**(fields | overrides)).full_clean(validate_unique=False, validate_constraints=False)

    def test_seat_row_and_column_are_one_based(self):
        for field in ("row", "column"):
            with self.subTest(field=field), self.assertRaises(ValidationError):
                Seat._meta.get_field(field).clean(0, Seat())

    def test_new_device_has_no_usable_key(self):
        device = Device(device_identifier="GPS-06", device_type=Device.DeviceType.GPS_TRACKER)
        self.assertFalse(is_password_usable(device.device_key_hash))
        self.assertFalse(device.check_key(secrets.token_urlsafe(32)))
        self.assertIsNone(device.last_seen)

    def test_device_key_hashing_rotation_and_disabled_device(self):
        device = Device()
        first, second = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        device.set_key(first)
        self.assertNotEqual(device.device_key_hash, first)
        self.assertTrue(device.check_key(first))
        self.assertFalse(device.check_key(second))
        device.set_key(second)
        self.assertFalse(device.check_key(first))
        self.assertTrue(device.check_key(second))
        device.active = False
        self.assertFalse(device.check_key(second))

    def test_short_or_missing_device_keys_and_unknown_types_are_rejected(self):
        device = Device()
        for key in (None, "", "short", " " * 40):
            with self.subTest(key=key), self.assertRaises(ValidationError):
                device.set_key(key)
        with self.assertRaises(ValidationError):
            Device._meta.get_field("device_type").clean("UNKNOWN", device)

    def test_wgs84_points_reject_invalid_coordinates_and_dimensions(self):
        validate_wgs84_point(Point(90.4093, 24.7441, srid=4326))
        for value in (
            Point(181, 24), Point(90, 91), Point(float("inf"), 24), Point(),
            Point(90, 24, 1), Point(90, 24, srid=3857), LineString((90, 24), (91, 25)),
        ):
            with self.subTest(geometry=str(value)), self.assertRaises(ValidationError):
                validate_wgs84_point(value)

    def test_stop_requires_location_and_positive_sequence(self):
        stop = Stop(name="Town Hall", sequence=1)
        with self.assertRaises(ValidationError):
            stop.full_clean(exclude=["route"], validate_unique=False, validate_constraints=False)
        with self.assertRaises(ValidationError):
            Stop._meta.get_field("sequence").clean(0, stop)

    def test_route_requires_origin_and_destination(self):
        with self.assertRaises(ValidationError):
            Route(name="City Service").full_clean(validate_unique=False, validate_constraints=False)
