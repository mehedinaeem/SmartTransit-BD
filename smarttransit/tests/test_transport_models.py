"""Persistence and constraints must be verified against PostgreSQL/PostGIS."""
import secrets
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.gis.db.models.functions import Distance
from django.contrib.gis.geos import Point
from django.contrib.gis.measure import D
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.devices.models import Device
from apps.routes.models import Route, Stop
from apps.trips.models import Trip
from apps.vehicles.models import Seat, Vehicle


class TransportModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.vehicle = Vehicle.objects.create(vehicle_code="BUS-06", registration_number="TEST-06", capacity=40)
        cls.other_vehicle = Vehicle.objects.create(vehicle_code="BUS-07", registration_number="TEST-07", capacity=40)
        cls.route = Route.objects.create(name="City Service", origin="Town Hall", destination="Station")
        cls.other_route = Route.objects.create(name="Return Service", origin="Station", destination="Town Hall")
        cls.departure = timezone.now()

    def trip(self, **overrides):
        fields = {
            "vehicle": self.vehicle, "route": self.route, "departure_time": self.departure,
            "expected_arrival_time": self.departure + timedelta(hours=1),
        }
        return Trip.objects.create(**(fields | overrides))

    def test_vehicle_identifiers_are_unique_case_insensitively(self):
        for values in (
            {"vehicle_code": "bus-06", "registration_number": "OTHER-REG"},
            {"vehicle_code": "OTHER-CODE", "registration_number": "test-06"},
        ):
            with self.subTest(values=values), self.assertRaises(IntegrityError), transaction.atomic():
                Vehicle.objects.create(**values, capacity=40)

    def test_vehicle_capacity_and_status_constraints_reject_direct_updates(self):
        for values in ({"capacity": 0}, {"status": "UNKNOWN"}):
            with self.subTest(values=values), self.assertRaises(IntegrityError), transaction.atomic():
                Vehicle.objects.filter(pk=self.vehicle.pk).update(**values)

    def test_vehicle_timestamps_are_populated_and_updated(self):
        created_at = self.vehicle.created_at
        updated_at = self.vehicle.updated_at
        self.vehicle.capacity = 41
        self.vehicle.save()
        self.vehicle.refresh_from_db()
        self.assertEqual(self.vehicle.created_at, created_at)
        self.assertGreater(self.vehicle.updated_at, updated_at)

    def test_device_identifier_is_unique_across_vehicles(self):
        Device.objects.create(vehicle=self.vehicle, device_identifier="GPS-06", device_type="GPS_TRACKER")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Device.objects.create(vehicle=self.other_vehicle, device_identifier="GPS-06", device_type="RASPBERRY_PI")

    def test_device_type_constraint_and_persisted_key(self):
        device = Device.objects.create(vehicle=self.vehicle, device_identifier="GPS-06", device_type="GPS_TRACKER")
        key = secrets.token_urlsafe(32)
        device.set_key(key)
        device.save(update_fields=["device_key_hash"])
        device.refresh_from_db()
        self.assertTrue(device.check_key(key))
        self.assertNotEqual(device.device_key_hash, key)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Device.objects.filter(pk=device.pk).update(device_type="UNKNOWN")

    def test_seat_codes_are_unique_per_vehicle_not_globally(self):
        Seat.objects.create(vehicle=self.vehicle, seat_code="A1", row=1, column=1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Seat.objects.create(vehicle=self.vehicle, seat_code="a1", row=2, column=1)
        other = Seat.objects.create(vehicle=self.other_vehicle, seat_code="A1", row=1, column=1)
        self.assertFalse(other.blocked)

    def test_seat_positions_are_unique_within_a_vehicle(self):
        Seat.objects.create(vehicle=self.vehicle, seat_code="A1", row=1, column=1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Seat.objects.create(vehicle=self.vehicle, seat_code="A2", row=1, column=1)

    def test_seat_position_checks_apply_without_model_validation(self):
        for values in ({"row": 0, "column": 1}, {"row": 1, "column": 0}):
            with self.subTest(values=values), self.assertRaises(IntegrityError), transaction.atomic():
                Seat.objects.create(vehicle=self.vehicle, seat_code="A1", **values)

    def test_duplicate_route_description_is_rejected(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Route.objects.create(name="city service", origin="town hall", destination="station")

    def test_stop_sequence_is_unique_per_route(self):
        Stop.objects.create(route=self.route, name="Town Hall", location=Point(90.4, 24.7), sequence=1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Stop.objects.create(route=self.route, name="Station", location=Point(90.5, 24.8), sequence=1)
        Stop.objects.create(route=self.other_route, name="Town Hall", location=Point(90.4, 24.7), sequence=1)
        # Circular routes may visit a named stop more than once.
        Stop.objects.create(route=self.route, name="Town Hall", location=Point(90.4, 24.7), sequence=2)

    def test_stop_sequence_is_positive(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Stop.objects.create(route=self.route, name="Town Hall", location=Point(90.4, 24.7), sequence=0)

    def test_stop_geography_round_trip_and_database_distance_queries(self):
        origin = Point(90.4093, 24.7441, srid=4326)
        near = Stop.objects.create(route=self.route, name="Near", sequence=1, location=Point(90.4103, 24.7441, srid=4326))
        Stop.objects.create(route=self.route, name="Far", sequence=2, location=Point(91.0, 25.0, srid=4326))
        found = list(Stop.objects.filter(location__dwithin=(origin, D(km=1))).annotate(distance=Distance("location", origin)))
        self.assertEqual([stop.pk for stop in found], [near.pk])
        self.assertEqual(found[0].location.srid, 4326)
        self.assertGreater(found[0].distance.m, 90)
        self.assertLess(found[0].distance.m, 120)

    def test_vehicle_cannot_depart_on_two_trips_at_once(self):
        self.trip()
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.trip(route=self.other_route)
        self.trip(vehicle=self.other_vehicle)

    def test_cancelled_trips_release_the_departure_slot(self):
        self.trip(status=Trip.Status.CANCELLED)
        self.trip()

    def test_expected_arrival_must_follow_departure(self):
        for arrival in (self.departure, self.departure - timedelta(minutes=1)):
            with self.subTest(arrival=arrival), self.assertRaises(IntegrityError), transaction.atomic():
                self.trip(expected_arrival_time=arrival)

    def test_actual_arrival_cannot_precede_departure(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.trip(actual_arrival_time=self.departure - timedelta(seconds=1))

    def test_completed_trip_requires_actual_arrival(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.trip(status=Trip.Status.COMPLETED)
        completed = self.trip(status=Trip.Status.COMPLETED, actual_arrival_time=self.departure + timedelta(hours=1))
        self.assertIsNotNone(completed.actual_arrival_time)

    def test_unknown_trip_status_is_rejected(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.trip(status="UNKNOWN")

    def test_trip_references_protect_vehicle_and_route_history(self):
        self.trip()
        for asset in (self.vehicle, self.route):
            with self.subTest(model=type(asset).__name__), self.assertRaises(ProtectedError):
                asset.delete()

    def test_device_and_seat_references_protect_vehicle(self):
        Device.objects.create(vehicle=self.vehicle, device_identifier="GPS-06", device_type="GPS_TRACKER")
        Seat.objects.create(vehicle=self.other_vehicle, seat_code="A1", row=1, column=1)
        for vehicle in (self.vehicle, self.other_vehicle):
            with self.assertRaises(ProtectedError):
                vehicle.delete()

    def test_unused_route_deletion_cascades_to_its_stops(self):
        stop = Stop.objects.create(route=self.route, name="Town Hall", location=Point(90.4, 24.7), sequence=1)
        self.route.delete()
        self.assertFalse(Stop.objects.filter(pk=stop.pk).exists())

    def test_all_six_models_are_usable_in_admin(self):
        admin = get_user_model().objects.create_superuser(
            email="models-admin@example.com", name="Model Admin", password=secrets.token_urlsafe(32),
        )
        self.client.force_login(admin)
        for label in ("vehicles_vehicle", "vehicles_seat", "devices_device", "routes_route", "routes_stop", "trips_trip"):
            for page in ("changelist", "add"):
                with self.subTest(model=label, page=page):
                    self.assertEqual(self.client.get(reverse(f"admin:{label}_{page}")).status_code, 200)
