"""Seat policy, ORM bounds, database invariants and passenger API contract."""
from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.bookings.models import Booking
from apps.occupancy.states import BookingState, PhysicalState, SeatState, resolve_seat_state
from apps.routes.models import Route
from apps.trips.models import Trip
from apps.trips.services import get_trip_seat_states
from apps.vehicles.models import Seat, Vehicle


class SeatPolicyTests(SimpleTestCase):
    def test_authoritative_policy_respects_physical_occupancy(self):
        self.assertEqual(set(SeatState.values), {'AVAILABLE', 'RESERVED', 'OCCUPIED', 'BLOCKED'})
        for physical in PhysicalState:
            for booking in BookingState:
                self.assertEqual(resolve_seat_state(blocked=True, booking_state=booking,
                    physical_state=physical), SeatState.BLOCKED)
            self.assertEqual(resolve_seat_state(blocked=False, booking_state=BookingState.RESERVED,
                physical_state=physical), SeatState.OCCUPIED if physical == PhysicalState.OCCUPIED else SeatState.RESERVED)
            self.assertEqual(resolve_seat_state(blocked=False, booking_state=BookingState.FREE,
                physical_state=physical), SeatState.OCCUPIED if physical == PhysicalState.OCCUPIED else SeatState.AVAILABLE)


class TripSeatStateTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.passenger = User.objects.create_user(email='seats@example.com', name='Passenger', password='test-password')
        cls.vehicle = Vehicle.objects.create(vehicle_code='BUS-SEATS', registration_number='SEATS-01', capacity=40)
        cls.other_vehicle = Vehicle.objects.create(vehicle_code='OTHER-SEATS', registration_number='SEATS-02', capacity=40)
        cls.route = Route.objects.create(name='Seat route', origin='JKKNIU', destination='Mymensingh')
        now = timezone.now()
        cls.trip = Trip.objects.create(vehicle=cls.vehicle, route=cls.route, departure_time=now,
            expected_arrival_time=now+timedelta(hours=1), fare=Decimal('65.50'))
        cls.other_trip = Trip.objects.create(vehicle=cls.vehicle, route=cls.route,
            departure_time=now+timedelta(hours=2), expected_arrival_time=now+timedelta(hours=3))
        # Create out of order to verify row/column ordering, not primary key ordering.
        cls.blocked = Seat.objects.create(vehicle=cls.vehicle, seat_code='B2', row=2, column=2, blocked=True)
        cls.reserved = Seat.objects.create(vehicle=cls.vehicle, seat_code='A2', row=1, column=2)
        cls.available = Seat.objects.create(vehicle=cls.vehicle, seat_code='A1', row=1, column=1)
        cls.other_seat = Seat.objects.create(vehicle=cls.other_vehicle, seat_code='X1', row=1, column=1)
        Booking.objects.create(trip=cls.trip, seat=cls.reserved, passenger=cls.passenger)
        Booking.objects.create(trip=cls.trip, seat=cls.blocked, passenger=cls.passenger)

    def setUp(self):
        self.api = APIClient()
        self.url = reverse('trips:seats', args=[self.trip.pk])

    def test_service_contract_precedence_and_physical_unknown(self):
        with self.assertNumQueries(1):
            seats = get_trip_seat_states(self.trip)
        self.assertEqual([seat['seat_code'] for seat in seats], ['A1', 'A2', 'B2'])
        self.assertEqual([seat['final_state'] for seat in seats], ['AVAILABLE', 'RESERVED', 'BLOCKED'])
        self.assertEqual([seat['booking_state'] for seat in seats], ['FREE', 'RESERVED', 'RESERVED'])
        for seat in seats:
            self.assertEqual(seat['physical_state'], 'UNKNOWN')
            self.assertEqual(seat['fare'], Decimal('65.50'))
            self.assertEqual(set(seat), {'seat_id', 'seat_code', 'row', 'column', 'physical_state',
                                        'booking_state', 'final_state', 'fare'})

    def test_only_active_bookings_on_this_trip_reserve_seats(self):
        Booking.objects.create(trip=self.other_trip, seat=self.available, passenger=self.passenger)
        for status in [Booking.Status.CANCELLED, Booking.Status.COMPLETED]:
            Booking.objects.filter(trip=self.trip, seat=self.reserved).update(status=status)
            seats = get_trip_seat_states(self.trip)
            self.assertEqual(seats[0]['final_state'], 'AVAILABLE')
            self.assertEqual(seats[1]['final_state'], 'AVAILABLE')
        Booking.objects.create(trip=self.trip, seat=self.reserved, passenger=self.passenger)
        self.assertEqual(get_trip_seat_states(self.trip)[1]['final_state'], 'RESERVED')

    def test_query_count_stays_constant_for_larger_layout(self):
        for row in range(3, 13):
            seat = Seat.objects.create(vehicle=self.vehicle, seat_code=f'R{row}', row=row, column=1)
            Booking.objects.create(trip=self.trip, seat=seat, passenger=self.passenger)
        trip = Trip.objects.get(pk=self.trip.pk)  # No select_related required by the service.
        with self.assertNumQueries(1):
            seats = get_trip_seat_states(trip)
        self.assertEqual(len(seats), 13)
        self.assertEqual(sum(s['final_state'] == 'RESERVED' for s in seats), 11)

    def test_unknown_fare_zero_fare_empty_layout_and_unsaved_trip(self):
        self.trip.fare = None
        self.assertTrue(all(s['fare'] is None for s in get_trip_seat_states(self.trip)))
        self.trip.fare = Decimal('0.00')
        self.assertTrue(all(s['fare'] == 0 for s in get_trip_seat_states(self.trip)))
        self.trip.vehicle = self.other_vehicle
        Seat.objects.filter(pk=self.other_seat.pk).delete()
        self.assertEqual(get_trip_seat_states(self.trip), [])
        with self.assertRaises(ValueError):
            get_trip_seat_states(Trip(vehicle=self.vehicle, route=self.route))

    def test_active_booking_unique_and_seat_vehicle_validation(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Booking.objects.create(trip=self.trip, seat=self.reserved, passenger=self.passenger)
        booking = Booking(trip=self.trip, seat=self.other_seat, passenger=self.passenger)
        with self.assertRaises(ValidationError):
            booking.full_clean()
        self.trip.fare = Decimal('-1')
        with self.assertRaises(ValidationError):
            self.trip.full_clean()
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.trip.save()

    def test_api_auth_contract_and_methods(self):
        self.assertEqual(self.api.get(self.url).status_code, 403)
        self.api.force_authenticate(self.passenger)
        with self.assertNumQueries(2):
            response = self.api.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[1], {
            'seat_id': self.reserved.pk, 'seat_code': 'A2', 'row': 1, 'column': 2,
            'physical_state': 'UNKNOWN', 'booking_state': 'RESERVED',
            'final_state': 'RESERVED', 'fare': '65.50',
        })
        self.assertIn('no-store', response['Cache-Control'])
        for method in ['post', 'put', 'patch', 'delete']:
            self.assertEqual(getattr(self.api, method)(self.url, {}).status_code, 405)
        self.assertEqual(self.api.head(self.url).status_code, 200)
        for field in ['passenger', 'email', 'password', 'bookings']:
            self.assertNotIn(field, response.content.decode())

    def test_api_null_and_free_fares(self):
        self.api.force_authenticate(self.passenger)
        for fare, expected in [(None, None), (Decimal('0.00'), '0.00')]:
            self.trip.fare = fare
            self.trip.save()
            response = self.api.get(self.url)
            self.assertEqual(response.status_code, 200)
            self.assertTrue(all(seat['fare'] == expected for seat in response.json()))

    def test_session_authentication_and_all_active_roles(self):
        self.client.force_login(self.passenger)
        self.assertEqual(self.client.get(self.url).status_code, 200)
        for role in User.Role:
            self.passenger.role = role
            self.api.force_authenticate(self.passenger)
            self.assertEqual(self.api.get(self.url).status_code, 200)
        self.passenger.is_active = False
        self.assertEqual(self.api.get(self.url).status_code, 403)

    def test_unknown_trip_and_nonpublic_fleet(self):
        self.api.force_authenticate(self.passenger)
        self.assertEqual(self.api.get(reverse('trips:seats', args=[999999])).status_code, 404)
        self.assertEqual(self.api.get('/api/v1/trips/invalid/seats/').status_code, 404)
        self.vehicle.active = False
        self.vehicle.save()
        self.assertEqual(self.api.get(self.url).status_code, 404)
        self.vehicle.active = True
        self.vehicle.status = Vehicle.Status.RETIRED
        self.vehicle.save()
        self.assertEqual(self.api.get(self.url).status_code, 404)
        self.vehicle.status = Vehicle.Status.AVAILABLE
        self.vehicle.save()
        self.route.active = False
        self.route.save()
        self.assertEqual(self.api.get(self.url).status_code, 404)
