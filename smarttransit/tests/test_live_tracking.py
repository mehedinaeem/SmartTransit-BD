"""Passenger map access, safe snapshots, and PostGIS-backed fleet metadata."""
import json
from datetime import timedelta

from django.contrib.gis.geos import Point
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.dashboard.tracking import get_tracking_snapshot
from apps.routes.models import Route, Stop
from apps.trips.models import Trip
from apps.vehicles.models import Vehicle, VehicleLocation


class LiveTrackingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(email='map@example.com', name='Map Passenger', password='test-passenger-password')
        cls.bus = Vehicle.objects.create(vehicle_code='BUS-06', registration_number='MAP-06', capacity=40)
        cls.route = Route.objects.create(name='Campus service', origin='JKKNIU', destination='Mymensingh')
        Stop.objects.create(route=cls.route, name='Mymensingh', location=Point(90.4093, 24.7441), sequence=2)
        Stop.objects.create(route=cls.route, name='Trishal', location=Point(90.395, 24.58), sequence=1)
        cls.now = timezone.now()
        cls.trip = Trip.objects.create(vehicle=cls.bus, route=cls.route, departure_time=cls.now-timedelta(minutes=10),
                                       expected_arrival_time=cls.now+timedelta(hours=1), status=Trip.Status.IN_PROGRESS)
        cls.sample = VehicleLocation.objects.create(vehicle=cls.bus, location=Point(90.4, 24.6), speed_kmh='32.5', heading='148.2',
                                                    gps_fix=True, gps_timestamp=cls.now-timedelta(seconds=3), received_at=cls.now)

    def test_page_and_snapshot_require_session_login(self):
        for name in ('passenger-live', 'passenger-live-snapshot'):
            response = self.client.get(reverse('dashboard:'+name))
            self.assertEqual(response.status_code, 302)
            self.assertIn('/accounts/login/', response.url)

    def test_page_loads_local_leaflet_safe_json_and_active_navigation(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('dashboard:passenger-live'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '/static/vendor/leaflet/leaflet.js')
        self.assertContains(response, '/static/js/live.js')
        self.assertContains(response, 'id="vehicle-map"')
        self.assertIn('no-store', response['Cache-Control'])
        self.assertTrue(next(item for item in response.context['passenger_navigation'] if item['label'] == 'Live')['active'])
        self.assertEqual(response.context['tracking_data']['buses'][0]['vehicle_id'], 'BUS-06')

    def test_latest_capture_wins_over_late_receipt_and_invalid_fix(self):
        VehicleLocation.objects.create(vehicle=self.bus, location=Point(90, 24), speed_kmh=10, heading=0,
                                       gps_fix=True, gps_timestamp=self.now-timedelta(seconds=30), received_at=self.now)
        VehicleLocation.objects.create(vehicle=self.bus, location=Point(90, 24), speed_kmh=10, heading=0,
                                       gps_fix=False, gps_timestamp=self.now, received_at=self.now)
        VehicleLocation.objects.create(vehicle=self.bus, location=Point(90, 24), speed_kmh=10, heading=0,
                                       gps_fix=True, gps_timestamp=self.now+timedelta(minutes=2), received_at=self.now)
        VehicleLocation.objects.create(vehicle=self.bus, location=Point(90, 24), speed_kmh=10, heading=0,
                                       gps_fix=True, gps_timestamp=self.now-timedelta(seconds=1), received_at=self.now+timedelta(minutes=2))
        bus = get_tracking_snapshot()['buses'][0]
        self.assertEqual(bus['position']['latitude'], 24.6)
        self.assertEqual(bus['position']['speed'], 32.5)
        self.assertEqual([stop['name'] for stop in bus['route']['stops']], ['Trishal', 'Mymensingh'])
        self.assertIsNone(bus['available_seats'])
        self.assertIsNone(bus['next_stop'])

    def test_no_gps_or_active_trip_remains_honest(self):
        VehicleLocation.objects.all().delete()
        self.trip.status = Trip.Status.CANCELLED
        self.trip.save()
        bus = get_tracking_snapshot()['buses'][0]
        self.assertIsNone(bus['position'])
        self.assertIsNone(bus['route'])

    def test_only_active_nonretired_fleet_is_exposed_and_queries_are_bounded(self):
        Vehicle.objects.create(vehicle_code='OFF', registration_number='OFF', capacity=20, active=False)
        Vehicle.objects.create(vehicle_code='RETIRED', registration_number='RETIRED', capacity=20, status='RETIRED')
        for index in range(5):
            Vehicle.objects.create(vehicle_code=f'NEW-{index}', registration_number=f'NEW-{index}', capacity=20)
        with self.assertNumQueries(4):
            result = get_tracking_snapshot()
        self.assertEqual(len(result['buses']), 6)
        self.assertNotIn('OFF', [bus['vehicle_id'] for bus in result['buses']])

    def test_snapshot_is_private_read_only_and_has_no_device_credentials(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('dashboard:passenger-live-snapshot'))
        self.assertEqual(response.status_code, 200)
        self.assertIn('no-store', response['Cache-Control'])
        self.assertEqual(response.json()['buses'][0]['route']['destination'], 'Mymensingh')
        for field in ('device_key_hash', 'password', 'email', 'device_identifier'):
            self.assertNotIn(field, response.content.decode())
        self.assertEqual(self.client.post(reverse('dashboard:passenger-live-snapshot')).status_code, 405)

    def test_route_strings_cannot_break_out_of_json_script(self):
        self.route.destination = '</script><script>alert("bad")</script>'
        self.route.save()
        self.client.force_login(self.user)
        response = self.client.get(reverse('dashboard:passenger-live'))
        self.assertNotContains(response, '</script><script>alert(')
        encoded = response.content.decode().split('id="tracking-data" type="application/json">', 1)[1].split('</script>', 1)[0]
        self.assertEqual(json.loads(encoded)['buses'][0]['route']['destination'], self.route.destination)

    def test_empty_fleet_snapshot_is_valid(self):
        self.bus.active = False
        self.bus.save()
        self.assertEqual(get_tracking_snapshot()['buses'], [])

    def test_inactive_session_user_is_denied(self):
        self.client.force_login(self.user)
        self.user.is_active = False
        self.user.save()
        self.assertEqual(self.client.get(reverse('dashboard:passenger-live')).status_code, 302)
