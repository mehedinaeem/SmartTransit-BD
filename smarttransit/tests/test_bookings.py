"""Booking contract, constraints and real PostgreSQL concurrency."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from threading import Barrier
from unittest.mock import patch

from django.db import IntegrityError, close_old_connections, connection, connections, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.bookings.models import Booking
from apps.routes.models import Route
from apps.trips.models import Trip
from apps.trips.services import get_trip_seat_states
from apps.vehicles.models import Seat, Vehicle


class BookingFixtures:
    def make_fixtures(self):
        self.passenger = User.objects.create_user(email='booking@example.com', name='Account name', password='test-password')
        self.vehicle = Vehicle.objects.create(vehicle_code='BOOK-01', registration_number='BOOK-01', capacity=40)
        self.route = Route.objects.create(name='Booking route', origin='JKKNIU', destination='Mymensingh')
        now = timezone.now()
        self.trip = Trip.objects.create(vehicle=self.vehicle, route=self.route, departure_time=now+timedelta(hours=1),
            expected_arrival_time=now+timedelta(hours=2), fare=Decimal('65.50'))
        self.seat = Seat.objects.create(vehicle=self.vehicle, seat_code='A1', row=1, column=1)
        self.url = reverse('bookings:create')
        self.payload = {'trip_id': self.trip.pk, 'seat_id': self.seat.pk, 'passenger_name': 'Ayesha Rahman',
                        'phone': '01712345678', 'payment_method': 'BKASH'}
        self.api = APIClient()
        self.api.force_authenticate(self.passenger)

    def book(self, **updates):
        return self.api.post(self.url, {**self.payload, **updates}, format='json')


class BookingTests(BookingFixtures, TestCase):
    def setUp(self):
        self.make_fixtures()

    def assert_unavailable(self, response):
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json(), {'code': 'SEAT_NOT_AVAILABLE', 'message': 'This seat is no longer available.'})

    def test_successful_booking_records_owner_fare_and_prototype_choice(self):
        response = self.book(passenger_id=9999, status='CONFIRMED', fare='0.01', reference='FORGED')
        self.assertEqual(response.status_code, 201)
        booking = Booking.objects.get()
        self.assertEqual(booking.passenger, self.passenger)
        self.assertEqual(booking.passenger_name, 'Ayesha Rahman')
        self.assertEqual(booking.phone, '01712345678')
        self.assertEqual(booking.status, Booking.Status.PENDING)
        self.assertEqual(booking.payment_method, Booking.PaymentMethod.BKASH)
        self.assertEqual(booking.fare, Decimal('65.50'))
        self.assertRegex(booking.reference, rf'^STB-{timezone.localdate().year}-[A-Z0-9]{{5}}$')
        self.assertEqual(response.json()['reference'], booking.reference)
        self.assertEqual(response.json()['fare'], '65.50')
        self.assertIn('no-store', response['Cache-Control'])
        self.assertNotIn('passenger_id', response.json())
        self.assertEqual(get_trip_seat_states(self.trip)[0]['final_state'], 'RESERVED')
        self.trip.fare = Decimal('99.00')
        self.trip.save()
        booking.refresh_from_db()
        self.assertEqual(booking.fare, Decimal('65.50'))

    def test_double_booking_pending_and_confirmed(self):
        self.assertEqual(self.book().status_code, 201)
        for status in Booking.ACTIVE_STATUSES:
            Booking.objects.update(status=status)
            self.assert_unavailable(self.book())
        self.assertEqual(Booking.objects.count(), 1)

    def test_blocked_seat(self):
        self.seat.blocked = True
        self.seat.save()
        self.assert_unavailable(self.book())
        self.assertFalse(Booking.objects.exists())

    def test_invalid_seat_and_seat_from_another_vehicle(self):
        self.assertEqual(self.book(seat_id=999999).status_code, 400)
        other = Vehicle.objects.create(vehicle_code='OTHER-BOOK', registration_number='OTHER-BOOK', capacity=20)
        seat = Seat.objects.create(vehicle=other, seat_code='X1', row=1, column=1)
        self.assertEqual(self.book(seat_id=seat.pk).status_code, 400)
        self.assertFalse(Booking.objects.exists())

    def test_invalid_trip(self):
        self.assertEqual(self.book(trip_id=999999).status_code, 404)
        self.assertFalse(Booking.objects.exists())

    def test_cancelled_and_completed_trips(self):
        for status in [Trip.Status.CANCELLED, Trip.Status.COMPLETED]:
            self.trip.status = status
            self.trip.actual_arrival_time = self.trip.expected_arrival_time
            self.trip.save()
            response = self.book()
            self.assertEqual(response.status_code, 409)
            self.assertEqual(response.json()['code'], 'TRIP_NOT_BOOKABLE')
        self.assertFalse(Booking.objects.exists())

    def test_inactive_route_vehicle_and_unusable_fleet(self):
        self.route.active = False
        self.route.save()
        self.assertEqual(self.book().status_code, 409)
        self.route.active = True
        self.route.save()
        self.vehicle.active = False
        self.vehicle.save()
        self.assertEqual(self.book().status_code, 409)
        self.vehicle.active = True
        for status in [Vehicle.Status.RETIRED, Vehicle.Status.MAINTENANCE]:
            self.vehicle.status = status
            self.vehicle.save()
            self.assertEqual(self.book().status_code, 409)
        self.assertFalse(Booking.objects.exists())

    def test_all_payment_methods_and_in_progress_trip(self):
        self.trip.status = Trip.Status.IN_PROGRESS
        self.trip.save()
        for method in Booking.PaymentMethod:
            response = self.book(payment_method=method)
            self.assertEqual(response.status_code, 201)
            self.assertEqual(response.json()['status'], 'PENDING')
            self.assertEqual(response.json()['payment_method'], method)
            Booking.objects.filter(pk=response.json()['id']).update(status=Booking.Status.CANCELLED)

    def test_cancelled_and_completed_booking_do_not_hold_seat(self):
        for status in [Booking.Status.CANCELLED, Booking.Status.COMPLETED]:
            Booking.objects.create(trip=self.trip, seat=self.seat, passenger=self.passenger, status=status)
        self.assertEqual(self.book().status_code, 201)
        self.assertEqual(Booking.objects.count(), 3)

    def test_validation_missing_fields_types_and_payment_choice(self):
        for field in self.payload:
            payload = dict(self.payload)
            payload.pop(field)
            self.assertEqual(self.api.post(self.url, payload, format='json').status_code, 400)
        for update in [dict(trip_id='abc'), dict(seat_id=-1), dict(passenger_name='   '),
                       dict(phone='not a phone'), dict(payment_method='PAYPAL')]:
            self.assertEqual(self.book(**update).status_code, 400)
        self.assertFalse(Booking.objects.exists())

    def test_no_fare_rejected_and_free_fare_supported(self):
        self.trip.fare = None
        self.trip.save()
        self.assertEqual(self.book().status_code, 409)
        self.assertFalse(Booking.objects.exists())
        self.trip.fare = Decimal('0.00')
        self.trip.save()
        self.assertEqual(self.book().json()['fare'], '0.00')

    def test_database_guard_pending_confirmed_pair(self):
        Booking.objects.create(trip=self.trip, seat=self.seat, passenger=self.passenger, status='PENDING')
        with self.assertRaises(IntegrityError), transaction.atomic():
            Booking.objects.create(trip=self.trip, seat=self.seat, passenger=self.passenger, status='CONFIRMED')

    def test_database_conflict_is_returned_as_409(self):
        Booking.objects.create(trip=self.trip, seat=self.seat, passenger=self.passenger)
        with patch('apps.bookings.services.Booking.objects.filter') as query:
            query.return_value.exists.return_value = False
            self.assert_unavailable(self.book())
        self.assertEqual(Booking.objects.count(), 1)

    def test_same_seat_on_different_trip_and_different_seat_on_same_trip(self):
        self.assertEqual(self.book().status_code, 201)
        other_trip = Trip.objects.create(vehicle=self.vehicle, route=self.route,
            departure_time=self.trip.departure_time+timedelta(hours=3),
            expected_arrival_time=self.trip.expected_arrival_time+timedelta(hours=3), fare=65)
        self.assertEqual(self.book(trip_id=other_trip.pk).status_code, 201)
        other_seat = Seat.objects.create(vehicle=self.vehicle, seat_code='A2', row=1, column=2)
        self.assertEqual(self.book(seat_id=other_seat.pk).status_code, 201)

    def test_reference_collision_retries_with_savepoint(self):
        existing = Booking.objects.create(trip=self.trip, seat=self.seat, passenger=self.passenger, status='CANCELLED')
        year = timezone.localdate().year
        with patch('apps.bookings.services.generate_booking_reference', side_effect=[existing.reference, f'STB-{year}-ZZZZZ']):
            response = self.book()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['reference'], f'STB-{year}-ZZZZZ')

    def test_reference_exhaustion_rolls_back(self):
        existing = Booking.objects.create(trip=self.trip, seat=self.seat, passenger=self.passenger, status='CANCELLED')
        with patch('apps.bookings.services.generate_booking_reference', return_value=existing.reference):
            self.assertEqual(self.book().status_code, 503)
        self.assertEqual(Booking.objects.count(), 1)

    def test_session_role_csrf_and_read_methods(self):
        self.api.force_authenticate(None)
        self.assertEqual(self.book().status_code, 403)
        self.passenger.role = User.Role.OPERATOR
        self.api.force_authenticate(self.passenger)
        self.assertEqual(self.book().status_code, 403)
        self.passenger.role = User.Role.PASSENGER
        self.passenger.is_active = False
        self.assertEqual(self.book().status_code, 403)
        csrf_api = APIClient(enforce_csrf_checks=True)
        csrf_api.force_login(User.objects.get(pk=self.passenger.pk))
        self.assertEqual(csrf_api.post(self.url, self.payload, format='json').status_code, 403)
        csrf_api.get(reverse('dashboard:passenger-trip-seats', args=[self.trip.pk]))
        token = csrf_api.cookies['csrftoken'].value
        self.assertEqual(csrf_api.post(self.url, self.payload, format='json', HTTP_X_CSRFTOKEN=token).status_code, 201)
        for method in ['get', 'put', 'patch', 'delete']:
            self.assertEqual(getattr(csrf_api, method)(self.url, HTTP_X_CSRFTOKEN=token).status_code, 405)


class BookingConcurrencyTests(BookingFixtures, TransactionTestCase):
    def test_simultaneous_requests_only_one_can_reserve(self):
        self.make_fixtures()
        barrier = Barrier(2)

        def request_booking():
            close_old_connections()
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SET lock_timeout = '5s'")
                client = APIClient()
                client.force_authenticate(self.passenger)
                barrier.wait(timeout=5)
                response = client.post(self.url, self.payload, format='json')
                return response.status_code, response.json()
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: request_booking(), range(2)))
        self.assertEqual(sorted(code for code, _ in results), [201, 409])
        self.assertEqual(next(body for code, body in results if code == 409), {
            'code': 'SEAT_NOT_AVAILABLE', 'message': 'This seat is no longer available.',
        })
        self.assertEqual(Booking.objects.filter(trip=self.trip, seat=self.seat, status__in=Booking.ACTIVE_STATUSES).count(), 1)


class BookingMigrationTests(BookingFixtures, TransactionTestCase):
    def test_existing_active_reservation_is_preserved(self):
        self.make_fixtures()
        old_target = [('bookings', '0001_initial')]
        executor = MigrationExecutor(connection)
        new_target = executor.loader.graph.leaf_nodes()
        executor.migrate(old_target)
        try:
            old_apps = executor.loader.project_state(old_target).apps
            legacy = old_apps.get_model('bookings', 'Booking').objects.create(
                trip_id=self.trip.pk, seat_id=self.seat.pk,
                passenger_id=self.passenger.pk, status='ACTIVE',
            )
        finally:
            MigrationExecutor(connection).migrate(new_target)
        booking = Booking.objects.get(pk=legacy.pk)
        self.assertEqual(booking.status, Booking.Status.CONFIRMED)
        self.assertEqual(booking.passenger_name, self.passenger.name)
        self.assertEqual(booking.fare, self.trip.fare)
        self.assertIsNone(booking.payment_method)
        self.assertRegex(booking.reference, r'^STB-\d{4}-[A-Z0-9]{5}$')
        self.assertEqual(get_trip_seat_states(self.trip)[0]['final_state'], 'RESERVED')
        self.assertEqual(self.book().status_code, 409)
