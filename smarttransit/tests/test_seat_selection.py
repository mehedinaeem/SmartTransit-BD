"""Seat-map layout, passenger access and reusable monitoring presentation."""
from datetime import timedelta
from decimal import Decimal
from html.parser import HTMLParser

from django.core.exceptions import PermissionDenied
from django.template.loader import render_to_string
from django.test import RequestFactory, SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.bookings.models import Booking
from apps.dashboard.views import passenger_trip_seats
from apps.occupancy.presentation import build_seat_layout
from apps.routes.models import Route
from apps.trips.models import Trip
from apps.vehicles.models import Seat, Vehicle


class SeatButtons(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.seats = {}
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'button' and 'data-seat-id' in attrs:
            self.seats[attrs['data-seat-code']] = attrs


class SeatLayoutTests(SimpleTestCase):
    def test_coordinates_gaps_wide_rows_and_no_invented_seats(self):
        seats = [dict(seat_id=i, seat_code=str(i), row=row, column=column,
                      final_state='AVAILABLE', fare=None)
                 for i, (row, column) in enumerate([(3, 5), (1, 3), (1, 1)], 1)]
        rows = build_seat_layout(seats)
        self.assertEqual([r['number'] for r in rows], [1, 3])
        self.assertEqual(rows[0]['left'], [seats[2], None])
        self.assertEqual(rows[0]['right'], [seats[1], None, None])
        self.assertEqual(rows[1]['right'], [None, None, seats[0]])
        self.assertEqual(build_seat_layout([]), [])

    def test_all_state_styles_and_disabled_semantics(self):
        states = [dict(seat_id=i, seat_code=f'A{i}', row=1, column=i,
                       final_state=state, fare=Decimal('65.50'))
                  for i, state in enumerate(['AVAILABLE', 'RESERVED', 'OCCUPIED', 'BLOCKED'], 1)]
        context = {'seat_rows': build_seat_layout(states), 'selectable': True}
        html = render_to_string('components/seat_map.html', context)
        buttons = SeatButtons(html).seats
        self.assertNotIn('disabled', buttons['A1'])
        for code in ['A2', 'A3', 'A4']:
            self.assertIn('disabled', buttons[code])
        self.assertEqual(buttons['A1']['data-fare'], '65.50')
        for state in ['AVAILABLE', 'RESERVED', 'OCCUPIED', 'SELECTED', 'BLOCKED']:
            self.assertIn(f'data-state="{state}"', html)
        context.pop('selectable')
        readonly = render_to_string('components/seat_map.html', context)
        self.assertNotIn('<button', readonly)
        self.assertNotIn('data-seat-id', readonly)
        self.assertIn('OCCUPIED', readonly)
        self.assertIn('Driver', readonly)


class PassengerSeatPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(email='picker@example.com', name='Passenger', password='test-password')
        cls.vehicle = Vehicle.objects.create(vehicle_code='PICKER', registration_number='PICKER-01', capacity=12)
        cls.route = Route.objects.create(name='Campus', origin='JKKNIU', destination='Mymensingh')
        now = timezone.now()
        cls.trip = Trip.objects.create(vehicle=cls.vehicle, route=cls.route, departure_time=now,
            expected_arrival_time=now+timedelta(hours=1), fare=Decimal('65.50'))
        cls.seats = []
        for row, prefix in enumerate('ABC', 1):
            for column in range(1, 5):
                cls.seats.append(Seat.objects.create(vehicle=cls.vehicle,
                    seat_code=f'{prefix}{column}', row=row, column=column, blocked=prefix == 'C'))
        Booking.objects.create(trip=cls.trip, seat=cls.seats[1], passenger=cls.user)

    def setUp(self):
        self.url = reverse('dashboard:passenger-trip-seats', args=[self.trip.pk])

    def test_page_requires_session_and_is_read_only(self):
        self.assertEqual(self.client.get(self.url).status_code, 302)
        self.client.force_login(self.user)
        for method in ['post', 'put', 'patch', 'delete']:
            self.assertEqual(getattr(self.client, method)(self.url).status_code, 405)
        self.assertEqual(self.client.head(self.url).status_code, 200)

    def test_layout_prices_status_controls_and_navigation(self):
        self.client.force_login(self.user)
        response = self.client.get(self.url)
        for value in ['Choose your seat', 'Driver', 'JKKNIU → Mymensingh',
                      'Selected Seat', 'Fare', 'Continue Booking', 'None selected',
                      '/static/js/seats.js', '/static/css/seats.css', 'A1', 'B4', 'C4']:
            self.assertContains(response, value)
        buttons = SeatButtons(response.content.decode()).seats
        self.assertEqual(len(buttons), 12)
        self.assertNotIn('disabled', buttons['A1'])
        self.assertIn('disabled', buttons['A2'])
        self.assertIn('disabled', buttons['C1'])
        self.assertEqual(buttons['A1']['data-fare'], '65.50')
        self.assertIn('no-store', response['Cache-Control'])
        self.assertTrue(next(x for x in response.context['passenger_navigation'] if x['label'] == 'Routes')['active'])

    def test_render_uses_two_queries_with_related_trip_and_batched_states(self):
        request = RequestFactory().get(self.url)
        request.user = self.user
        with self.assertNumQueries(2):
            response = passenger_trip_seats(request, self.trip.pk)
        self.assertEqual(response.status_code, 200)

    def test_empty_layout_unknown_fare_and_free_trip(self):
        self.client.force_login(self.user)
        for fare, expected in [(None, ''), (Decimal('0.00'), '0.00')]:
            self.trip.fare = fare
            self.trip.save()
            buttons = SeatButtons(self.client.get(self.url).content.decode()).seats
            self.assertEqual(buttons['A1']['data-fare'], expected)
        Booking.objects.all().delete()
        Seat.objects.all().delete()
        response = self.client.get(self.url)
        self.assertContains(response, 'No seat layout configured')
        self.assertEqual(SeatButtons(response.content.decode()).seats, {})

    def test_ended_trips_use_read_only_layout(self):
        self.client.force_login(self.user)
        for status in [Trip.Status.CANCELLED, Trip.Status.COMPLETED]:
            self.trip.status = status
            self.trip.actual_arrival_time = self.trip.expected_arrival_time
            self.trip.save()
            response = self.client.get(self.url)
            self.assertContains(response, 'Seat selection is closed')
            self.assertEqual(SeatButtons(response.content.decode()).seats, {})

    def test_nonpublic_and_unknown_trips_are_hidden(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get('/app/trip/999999/seats/').status_code, 404)
        self.assertEqual(self.client.get('/app/trip/invalid/seats/').status_code, 404)
        self.vehicle.active = False
        self.vehicle.save()
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.vehicle.active = True
        self.vehicle.status = Vehicle.Status.RETIRED
        self.vehicle.save()
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.vehicle.status = Vehicle.Status.AVAILABLE
        self.vehicle.save()
        self.route.active = False
        self.route.save()
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_active_roles_can_view_and_inactive_users_cannot(self):
        request = RequestFactory().get(self.url)
        request.user = self.user
        for role in User.Role:
            request.user.role = role
            self.assertEqual(passenger_trip_seats(request, self.trip.pk).status_code, 200)
        request.user.is_active = False
        with self.assertRaises(PermissionDenied):
            passenger_trip_seats(request, self.trip.pk)

    def test_route_and_seat_values_are_escaped(self):
        self.client.force_login(self.user)
        self.route.origin = '<img src=x onerror=alert(1)>'
        self.route.save()
        self.seats[0].seat_code = '<img>'
        self.seats[0].save()
        response = self.client.get(self.url)
        self.assertNotContains(response, '<img')
        self.assertContains(response, '&lt;img&gt;')
        self.assertContains(response, '&lt;img src=x')

    def test_bus_and_route_pages_link_to_trip_seats(self):
        self.trip.status = Trip.Status.IN_PROGRESS
        self.trip.save()
        self.client.force_login(self.user)
        for url in [reverse('dashboard:passenger-routes'), reverse('dashboard:passenger-bus', args=[self.vehicle.pk])]:
            self.assertContains(self.client.get(url), self.url)
