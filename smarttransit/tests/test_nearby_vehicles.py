"""PostGIS radius and latest-sample semantics; no Python distance computation."""
from datetime import timedelta
from unittest.mock import patch

from django.contrib.gis.geos import Point
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.routes.models import Route
from apps.trips.models import Trip
from apps.vehicles.models import Vehicle, VehicleLocation
from apps.vehicles.nearby import find_nearby_vehicles


class NearbyVehiclesTests(TestCase):
    def setUp(self):
        self.now = timezone.now()
        self.client = APIClient()
        self.user = User.objects.create_user(email='nearby@example.com', name='Passenger', password='test-password')
        self.client.force_login(self.user)
        self.url = '/api/v1/vehicles/nearby/'
        self.params = {'latitude': 24.75, 'longitude': 90.40, 'radius_km': 5}

    def bus(self, code, lon=90.40, lat=24.75, seconds=3, **kwargs):
        vehicle = Vehicle.objects.create(vehicle_code=code, registration_number=code, capacity=40, **kwargs)
        self.location(vehicle, lon, lat, seconds)
        return vehicle

    def location(self, bus, lon=90.40, lat=24.75, seconds=3, fix=True):
        return VehicleLocation.objects.create(vehicle=bus, location=Point(lon, lat), speed_kmh='32.5', heading='148.2',
                                              gps_fix=fix, gps_timestamp=self.now-timedelta(seconds=seconds), received_at=self.now)

    def test_nearest_first_distance_is_computed_by_postgis_with_bounded_sql(self):
        self.bus('FAR', lon=90.42); self.bus('NEAR', lon=90.401); self.bus('OUTSIDE', lon=91)
        with CaptureQueriesContext(connection) as queries:
            result = find_nearby_vehicles(**self.params)
        self.assertEqual([row['vehicle_id'] for row in result['results']], ['NEAR','FAR'])
        self.assertAlmostEqual(result['results'][0]['distance_km'], .101, delta=.01)
        sql = queries[0]['sql'].lower()
        self.assertIn('st_dwithin', sql)
        self.assertIn('st_distance', sql)
        self.assertIn('limit 101', sql)
        self.assertIn('order by', sql)
        self.assertLessEqual(len(queries), 2)

    def test_latest_position_outside_radius_does_not_resurrect_nearby_history(self):
        bus = self.bus('MOVED', seconds=30)
        self.location(bus, lon=91, seconds=1)
        self.assertEqual(self.client.get(self.url, self.params).json()['results'], [])

    def test_stale_and_no_fix_and_inactive_and_retired_are_excluded(self):
        self.bus('STALE', seconds=121)
        invalid = self.bus('NO-FIX', seconds=30); self.location(invalid, seconds=1, fix=False)
        self.bus('INACTIVE', active=False); self.bus('RETIRED', status=Vehicle.Status.RETIRED)
        self.bus('FRESH')
        self.assertEqual([row['vehicle_id'] for row in self.client.get(self.url, self.params).json()['results']], ['FRESH'])

    def test_delayed_receipt_never_replaces_newer_capture(self):
        bus = self.bus('LATEST', lon=90.401)
        older = self.location(bus, lon=90.43, seconds=30)
        older.received_at = self.now + timedelta(microseconds=1); older.save()
        self.assertEqual(self.client.get(self.url, self.params).json()['results'][0]['longitude'], 90.401)

    def test_freshness_boundary_and_future_clock_tolerance(self):
        self.bus('BOUNDARY', seconds=120); self.bus('FUTURE', seconds=-60)
        self.bus('OK-CLOCK', seconds=-10)
        with patch('apps.vehicles.nearby.timezone.now', return_value=self.now):
            result = find_nearby_vehicles(**self.params)
        self.assertEqual([row['vehicle_id'] for row in result['results']], ['OK-CLOCK'])

    def test_route_filter_uses_current_in_progress_trip_not_historical_assignment(self):
        bus = self.bus('ROUTED')
        old = Route.objects.create(name='Old', origin='Old origin', destination='Old destination')
        current = Route.objects.create(name='Campus', origin='JKKNIU', destination='Mymensingh')
        for route, minutes in [(old, 20), (current, 10)]:
            Trip.objects.create(vehicle=bus, route=route, departure_time=self.now-timedelta(minutes=minutes),
                                expected_arrival_time=self.now+timedelta(hours=1), status='IN_PROGRESS')
        response = self.client.get(self.url, {**self.params, 'route_id': current.pk})
        self.assertEqual(response.json()['results'][0]['route']['origin'], 'JKKNIU')
        self.assertEqual(self.client.get(self.url, {**self.params,'route_id':old.pk}).json()['results'], [])
        self.assertEqual(self.client.get(self.url, {**self.params,'q':'Mymensingh'}).json()['count'], 1)
        self.assertEqual(self.client.get(self.url, {**self.params,'q':'Unknown'}).json()['count'], 0)

    def test_response_contract_unknown_seats_and_no_fake_route(self):
        self.bus('BUS-06')
        response = self.client.get(self.url, self.params)
        self.assertEqual(response.status_code, 200)
        row = response.json()['results'][0]
        self.assertEqual(set(row), {'vehicle_id','route','latitude','longitude','distance_km','speed','heading','available_seats','last_update','status'})
        self.assertIsNone(row['route']); self.assertIsNone(row['available_seats'])
        self.assertEqual(row['status'], 'live'); self.assertEqual(row['speed'], 32.5)
        self.assertIn('no-store', response['Cache-Control'])

    def test_input_validation_rejects_missing_nonfinite_invalid_and_unbounded_values(self):
        for params in ({}, {'latitude':24}, {**self.params,'latitude':'NaN'}, {**self.params,'longitude':'Infinity'},
                       {**self.params,'latitude':91}, {**self.params,'longitude':-181}, {**self.params,'radius_km':0},
                       {**self.params,'radius_km':51}, {**self.params,'route_id':'bad'}, {**self.params,'route_id':0},
                       {**self.params,'q':'x'*101}):
            with self.subTest(params=params):
                self.assertEqual(self.client.get(self.url,params).status_code, 400)

    def test_session_required_and_read_only(self):
        self.client.logout()
        self.assertEqual(self.client.get(self.url,self.params).status_code, 403)
        self.client.force_login(self.user)
        self.assertEqual(self.client.post(self.url,self.params).status_code, 405)

    def test_result_count_is_capped_and_truncation_is_explicit(self):
        for index in range(102): self.bus(f'BUS-{index:03d}')
        response = self.client.get(self.url,self.params).json()
        self.assertEqual(response['count'],100); self.assertTrue(response['truncated'])
