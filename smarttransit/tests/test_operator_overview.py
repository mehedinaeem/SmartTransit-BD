"""Real-only operational summaries, visibility and bounded fleet queries."""
from datetime import datetime, timedelta, timezone as dt_timezone
from decimal import Decimal

from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied
from django.contrib.gis.geos import Point
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.bookings.models import Booking
from apps.dashboard.context_processors import navigation
from apps.dashboard.operator_services import FLEET_PREVIEW_LIMIT, get_operator_overview
from apps.dashboard.views import operator_overview
from apps.devices.models import Device
from apps.occupancy.models import OccupancyEvent
from apps.routes.models import Route
from apps.trips.models import Trip
from apps.vehicles.models import Seat, Vehicle, VehicleLocation


class OperatorEmptyOverviewTests(TestCase):
    def test_no_real_records_means_no_data_not_sample_metrics(self):
        result = get_operator_overview()
        self.assertTrue(all(metric['value'] is None for metric in result['metrics']))
        self.assertEqual(result['fleet_rows'], [])
        self.assertEqual(result['activity'], [])
        request = RequestFactory().get('/operator/')
        request.user = User(pk=1, name='Operator', role=User.Role.OPERATOR)
        response = operator_overview(request)
        html = response.content.decode()
        for label in ['Total Vehicles', 'Active Vehicles', 'Bookings Today', 'Passengers Today',
                      'Average Occupancy', 'Live Fleet preview', 'Recent Activity', 'Fleet Status']:
            self.assertIn(label, html)
        self.assertGreaterEqual(html.count('No data available'), 8)
        for fake in ['1,482', '384', 'Demo data', 'STB-2026-84K2P', 'Backend Connected']:
            self.assertNotIn(fake, html)


class OperatorOverviewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.now = timezone.now()
        cls.operator = User.objects.create_user(email='ops@example.com', name='Operations User',
                                                password='test-pass', role=User.Role.OPERATOR)
        cls.passenger = User.objects.create_user(email='pax-ops@example.com', name='Passenger', password='test-pass')
        cls.route = Route.objects.create(name='Dhaka–Mymensingh service', origin='Dhaka', destination='Mymensingh')
        cls.bus = Vehicle.objects.create(vehicle_code='BD-06', registration_number='DHAKA-06', capacity=2, status='IN_SERVICE')
        cls.seats = [Seat.objects.create(vehicle=cls.bus, seat_code=f'A{i}', row=1, column=i) for i in [1, 2]]
        cls.trip = Trip.objects.create(vehicle=cls.bus, route=cls.route, status='IN_PROGRESS',
            departure_time=cls.now-timedelta(minutes=30), expected_arrival_time=cls.now+timedelta(hours=1), fare=65)
        cls.pi = Device.objects.create(vehicle=cls.bus, device_identifier='OPS-PI', device_type='RASPBERRY_PI')
        cls.gps = VehicleLocation.objects.create(vehicle=cls.bus, location=Point(90.42, 23.82),
            gps_fix=True, speed_kmh=32, heading=0, gps_timestamp=cls.now-timedelta(seconds=3), received_at=cls.now)

    def metrics(self, result):
        return {metric['label']: metric['value'] for metric in result['metrics']}

    def observe(self, confidence='.96', age=1):
        for seat, physical in zip(self.seats, ['OCCUPIED', 'EMPTY']):
            OccupancyEvent.objects.create(vehicle=self.bus, device=self.pi, seat=seat,
                timestamp=self.now-timedelta(seconds=age), received_at=self.now,
                model_version='seat-yolo-test', physical_state=physical, confidence=confidence)

    def test_recorded_counts_and_complete_occupancy(self):
        self.observe()
        Booking.objects.create(trip=self.trip, seat=self.seats[0], passenger=self.passenger)
        result = get_operator_overview(now=self.now)
        metrics = self.metrics(result)
        self.assertEqual(metrics['Total Vehicles'], 1)
        self.assertEqual(metrics['Active Vehicles'], 1)
        self.assertEqual(metrics['Bookings Today'], 1)
        self.assertIsNone(metrics['Passengers Today'])
        self.assertEqual(metrics['Average Occupancy'], Decimal('50'))
        row = result['fleet_rows'][0]
        self.assertEqual(row['trip'].route.origin, 'Dhaka')
        self.assertEqual(row['gps_label'], 'Live GPS')
        self.assertEqual(row['gps_age'], 3)
        self.assertEqual(row['occupancy'], '1 / 2')

    def test_no_observations_stale_low_confidence_and_incomplete_layout_are_not_zero(self):
        self.assertIsNone(self.metrics(get_operator_overview(now=self.now))['Average Occupancy'])
        for confidence, age in [('.1', 1), ('.96', 600)]:
            OccupancyEvent.objects.all().delete()
            self.observe(confidence=confidence, age=age)
            self.assertIsNone(self.metrics(get_operator_overview(now=self.now))['Average Occupancy'])
        OccupancyEvent.objects.all().delete()
        self.observe()
        self.bus.capacity = 40
        self.bus.save()
        self.assertIsNone(self.metrics(get_operator_overview(now=self.now))['Average Occupancy'])

    def test_known_zero_and_zero_active_counts_remain_numeric(self):
        self.observe()
        OccupancyEvent.objects.update(physical_state='EMPTY')
        self.assertEqual(self.metrics(get_operator_overview(now=self.now))['Average Occupancy'], Decimal(0))
        self.bus.active = False
        self.bus.save()
        metrics = self.metrics(get_operator_overview(now=self.now))
        self.assertEqual(metrics['Total Vehicles'], 1)
        self.assertEqual(metrics['Active Vehicles'], 0)
        self.assertIsNone(metrics['Average Occupancy'])

    def test_bookings_today_use_local_day_and_do_not_become_boardings(self):
        now = datetime(2030, 3, 10, 3, tzinfo=dt_timezone.utc)  # 09:00 in Bangladesh.
        yesterday = Booking.objects.create(trip=self.trip, seat=self.seats[0], passenger=self.passenger, status='CANCELLED')
        today = Booking.objects.create(trip=self.trip, seat=self.seats[0], passenger=self.passenger, status='COMPLETED')
        Booking.objects.filter(pk=yesterday.pk).update(created_at=datetime(2030, 3, 9, 17, 59, tzinfo=dt_timezone.utc))
        Booking.objects.filter(pk=today.pk).update(created_at=datetime(2030, 3, 9, 18, 0, tzinfo=dt_timezone.utc))
        metrics = self.metrics(get_operator_overview(now=now))
        self.assertEqual(metrics['Bookings Today'], 1)
        self.assertIsNone(metrics['Passengers Today'])
        Booking.objects.filter(pk=today.pk).update(created_at=datetime(2030, 3, 9, 17, 59, tzinfo=dt_timezone.utc))
        self.assertEqual(self.metrics(get_operator_overview(now=now))['Bookings Today'], 0)

    def test_latest_valid_gps_and_latest_current_trip_are_selected(self):
        VehicleLocation.objects.create(vehicle=self.bus, location=Point(90, 24), gps_fix=False, speed_kmh=99,
            heading=0, gps_timestamp=self.now, received_at=self.now)
        newer = Trip.objects.create(vehicle=self.bus, route=self.route, status='IN_PROGRESS',
            departure_time=self.now-timedelta(minutes=5), expected_arrival_time=self.now+timedelta(hours=1))
        result = get_operator_overview(now=self.now)
        self.assertEqual(result['fleet_rows'][0]['trip'].pk, newer.pk)
        self.assertEqual(result['fleet_rows'][0]['gps_age'], 3)
        VehicleLocation.objects.filter(pk=self.gps.pk).update(gps_timestamp=self.now-timedelta(hours=1))
        self.assertEqual(get_operator_overview(now=self.now)['fleet_rows'][0]['gps_label'], 'Stale GPS')

    def test_fleet_status_is_an_exact_partition(self):
        Vehicle.objects.create(vehicle_code='MAINT', registration_number='MAINT', capacity=20, status='MAINTENANCE')
        Vehicle.objects.create(vehicle_code='RETIRED', registration_number='RETIRED', capacity=20, status='RETIRED')
        Vehicle.objects.create(vehicle_code='DISABLED', registration_number='DISABLED', capacity=20, active=False)
        result = get_operator_overview(now=self.now)
        self.assertEqual(result['fleet']['total'], 4)
        self.assertEqual(result['fleet']['active'], 1)
        self.assertEqual(result['fleet']['disabled'], 1)
        self.assertEqual(sum(row['count'] for row in result['fleet_status']), 4)
        self.assertNotIn('RETIRED', [row['vehicle'].vehicle_code for row in result['fleet_rows']])

    def test_preview_and_query_count_are_bounded_as_fleet_grows(self):
        for i in range(12):
            vehicle = Vehicle.objects.create(vehicle_code=f'EXTRA-{i:02}', registration_number=f'EXTRA-{i:02}', capacity=40)
            Trip.objects.create(vehicle=vehicle, route=self.route, status='IN_PROGRESS',
                departure_time=self.now-timedelta(minutes=5), expected_arrival_time=self.now+timedelta(hours=1))
        with self.assertNumQueries(8):
            result = get_operator_overview(now=self.now)
            for row in result['fleet_rows']:
                self.assertEqual(row['trip'].route.destination, 'Mymensingh')
        self.assertEqual(len(result['fleet_rows']), FLEET_PREVIEW_LIMIT)

    def test_activity_is_real_ordered_and_contains_no_passenger_contact_details(self):
        booking = Booking.objects.create(trip=self.trip, seat=self.seats[0], passenger=self.passenger,
            passenger_name='Private Passenger', phone='01712345678', email='private@example.com')
        Booking.objects.filter(pk=booking.pk).update(created_at=self.now-timedelta(minutes=2))
        self.observe()
        result = get_operator_overview(now=self.now)
        labels = [item['label'] for item in result['activity']]
        self.assertIn('Booking recorded', labels)
        self.assertIn('GPS sample received', labels)
        self.assertIn('Seat inference received', labels)
        self.assertEqual([item['at'] for item in result['activity']], sorted([item['at'] for item in result['activity']], reverse=True))
        self.assertNotIn('Private Passenger', str(result['activity']))
        self.assertNotIn('01712345678', str(result['activity']))
        self.assertNotIn('private@example.com', str(result['activity']))

    def test_page_permissions_methods_navigation_and_cache(self):
        url = reverse('dashboard:operator-overview')
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.passenger)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.operator)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertIn('no-store', response['Cache-Control'])
        self.assertContains(response, '/static/css/operator.css')
        self.assertEqual(self.client.post(url).status_code, 405)
        request = RequestFactory().get(url)
        request.user = self.operator
        items = navigation(request)['operator_navigation']
        self.assertEqual([item['label'] for item in items], ['Overview', 'Live Fleet', 'Vehicles', 'Routes',
            'Trips', 'Bookings', 'Seat Monitoring', 'Analytics', 'Alerts', 'Community', 'Devices', 'Settings'])
        self.assertTrue(items[0]['active'])
        self.operator.is_active = False
        with self.assertRaises(PermissionDenied):
            operator_overview(request)

    def test_frontend_values_are_escaped(self):
        self.bus.vehicle_code = '<img src=x>'
        self.bus.save()
        self.client.force_login(self.operator)
        response = self.client.get('/operator/')
        self.assertContains(response, '&lt;img src=x&gt;')
        self.assertNotContains(response, '<img src=x>')
