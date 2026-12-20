"""Passenger journey pages, missing data and bounded ORM query counts."""
from datetime import timedelta
from uuid import uuid4

from django.contrib.gis.geos import Point
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.dashboard.services import get_bus_details, get_passenger_routes
from apps.routes.models import Route, Stop
from apps.trips.models import Trip
from apps.vehicles.models import Seat, Vehicle, VehicleLocation


class PassengerJourneyTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(email='journey@example.com', name='Passenger', password='test-password')
        cls.bus = Vehicle.objects.create(vehicle_code='BUS-06', registration_number='ROUTE-06', capacity=40)
        cls.route = Route.objects.create(name='Campus service', origin='JKKNIU', destination='Mymensingh')
        cls.stops = [Stop.objects.create(route=cls.route, name=name, sequence=i,
                                        location=Point(90.4, 24.5 + i / 100))
                     for i, name in enumerate(['JKKNIU', 'Trishal', 'Bhaluka', 'Mymensingh'], 1)]
        cls.now = timezone.now()
        cls.trip = Trip.objects.create(vehicle=cls.bus, route=cls.route,
            departure_time=cls.now-timedelta(minutes=10), expected_arrival_time=cls.now+timedelta(hours=1),
            status=Trip.Status.IN_PROGRESS, occupied_seats=32, next_stop=cls.stops[1])
        Seat.objects.create(vehicle=cls.bus, seat_code='A1', row=1, column=1, blocked=True)
        VehicleLocation.objects.create(vehicle=cls.bus, location=Point(90.4, 24.52), speed_kmh=32,
            heading=0, gps_fix=True, gps_timestamp=cls.now-timedelta(seconds=3))

    def details_url(self, bus=None):
        return reverse('dashboard:passenger-bus', args=[(bus or self.bus).pk])

    def test_session_and_read_only_pages(self):
        for url in [reverse('dashboard:passenger-routes'), self.details_url()]:
            self.assertEqual(self.client.get(url).status_code, 302)
            self.client.force_login(self.user)
            self.assertEqual(self.client.post(url).status_code, 405)
            self.client.logout()

    def test_routes_links_ordered_stops_and_navigation(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('dashboard:passenger-routes'))
        self.assertContains(response, self.details_url())
        self.assertContains(response, 'JKKNIU → Mymensingh')
        self.assertTrue(next(x for x in response.context['passenger_navigation'] if x['label'] == 'Routes')['active'])
        self.assertIn('no-store', response['Cache-Control'])

    def test_details_metrics_progress_seats_and_actions(self):
        self.client.force_login(self.user)
        response = self.client.get(self.details_url())
        for value in ['BUS-06', 'JKKNIU → Mymensingh', 'On Route', '32 km/h', '32 / 40',
                      'Completed', 'Next Stop', 'Upcoming', 'Destination', 'Track Live',
                      'View Seats', 'Book Ticket', '?bus=BUS-06', 'A1', 'Blocked']:
            self.assertContains(response, value)
        self.assertEqual(response.context['available_seats'], 8)
        self.assertGreaterEqual(response.context['gps_age_seconds'], 3)
        self.assertLess(response.context['gps_age_seconds'], 10)
        self.assertIn('no-store', response['Cache-Control'])

    def test_services_queries_do_not_grow_with_routes_and_vehicles(self):
        for index in range(5):
            bus = Vehicle.objects.create(vehicle_code=f'EXTRA-{index}', registration_number=f'EXTRA-{index}', capacity=20)
            route = Route.objects.create(name=f'Extra {index}', origin='Campus', destination='City')
            Stop.objects.create(route=route, name='City', sequence=1, location=Point(90.4, 24.5))
            Trip.objects.create(vehicle=bus, route=route, status=Trip.Status.IN_PROGRESS,
                departure_time=self.now, expected_arrival_time=self.now+timedelta(hours=1))
        with self.assertNumQueries(3):
            routes = get_passenger_routes()
            for route in routes:
                list(route.stops.all())
                for trip in route.passenger_trips:
                    str(trip.vehicle.vehicle_code)
        with self.assertNumQueries(4):
            details = get_bus_details(self.bus.pk)
            list(details['vehicle'].seats.all())

    def test_missing_data_and_hidden_buses(self):
        self.client.force_login(self.user)
        self.trip.occupied_seats = None
        self.trip.next_stop = None
        self.trip.save()
        VehicleLocation.objects.all().delete()
        data = get_bus_details(self.bus.pk)
        self.assertIsNone(data['available_seats'])
        self.assertFalse(data['progress_available'])
        self.assertIsNone(data['gps_age_seconds'])
        self.trip.status = Trip.Status.CANCELLED
        self.trip.save()
        self.assertContains(self.client.get(self.details_url()), 'No active route assigned')
        for status in [Vehicle.Status.RETIRED, Vehicle.Status.AVAILABLE]:
            self.bus.status = status
            self.bus.active = status == Vehicle.Status.RETIRED
            self.bus.save()
            self.assertEqual(self.client.get(self.details_url()).status_code, 404)
        self.assertEqual(self.client.get(reverse('dashboard:passenger-bus', args=[uuid4()])).status_code, 404)
        self.assertEqual(self.client.get('/app/bus/invalid/').status_code, 404)

    def test_routes_choose_latest_current_trip_and_hide_inactive_routes(self):
        newer = Trip.objects.create(vehicle=self.bus, route=self.route,
            departure_time=self.now-timedelta(minutes=1),
            expected_arrival_time=self.now+timedelta(hours=1), status=Trip.Status.IN_PROGRESS)
        routes = get_passenger_routes()
        self.assertEqual([trip.pk for trip in routes[0].passenger_trips], [newer.pk])
        self.assertEqual(get_bus_details(self.bus.pk)['trip'].pk, newer.pk)
        self.route.active = False
        self.route.save()
        self.assertEqual(get_passenger_routes(), [])
        self.assertIsNone(get_bus_details(self.bus.pk)['trip'])

    def test_validation_and_defensive_unknown_values(self):
        self.trip.occupied_seats = 41
        with self.assertRaises(ValidationError):
            self.trip.clean()
        self.trip.save()
        self.assertIsNone(get_bus_details(self.bus.pk)['available_seats'])
        other = Route.objects.create(name='Other', origin='A', destination='B')
        self.stops[1].route = other
        self.stops[1].save()
        self.trip.refresh_from_db()
        self.trip.occupied_seats = 32
        with self.assertRaises(ValidationError):
            self.trip.clean()
        self.assertFalse(get_bus_details(self.bus.pk)['progress_available'])

    def test_invalid_gps_stale_data_and_html_escaping(self):
        VehicleLocation.objects.create(vehicle=self.bus, location=Point(90, 24), speed_kmh=99,
            heading=0, gps_fix=False, gps_timestamp=self.now)
        self.assertEqual(get_bus_details(self.bus.pk)['vehicle'].latest_speed, 32)
        VehicleLocation.objects.all().update(gps_timestamp=self.now-timedelta(hours=1))
        self.assertTrue(get_bus_details(self.bus.pk)['gps_stale'])
        self.route.origin = '<script>alert(1)</script>'
        self.route.save()
        self.client.force_login(self.user)
        for url in [reverse('dashboard:passenger-routes'), self.details_url()]:
            response = self.client.get(url)
            self.assertNotContains(response, '<script>alert(1)</script>')
            self.assertContains(response, '&lt;script&gt;')
