"""Complete authoritative policy matrix and freshness/confidence integration."""
from datetime import timedelta
from decimal import Decimal
from itertools import product

from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from apps.accounts.models import User
from apps.bookings.models import Booking
from apps.bookings.services import SeatNotAvailable, create_booking
from apps.devices.models import Device
from apps.occupancy.models import OccupancyEvent
from apps.occupancy.services.seat_reconciliation import reconcile_seat_state
from apps.occupancy.states import BookingState, PhysicalState
from apps.routes.models import Route
from apps.trips.models import Trip
from apps.trips.services import get_trip_seat_states
from apps.vehicles.models import Seat, Vehicle


class ReconciliationPolicyTests(SimpleTestCase):
    def test_every_state_combination(self):
        expected = {
            ('EMPTY', 'FREE'): 'AVAILABLE', ('EMPTY', 'RESERVED'): 'RESERVED',
            ('OCCUPIED', 'FREE'): 'OCCUPIED', ('OCCUPIED', 'RESERVED'): 'OCCUPIED',
            ('UNKNOWN', 'FREE'): 'AVAILABLE', ('UNKNOWN', 'RESERVED'): 'RESERVED',
        }
        for blocked, physical, booking in product([False, True], PhysicalState.values, BookingState.values):
            with self.subTest(blocked=blocked, physical=physical, booking=booking):
                self.assertEqual(reconcile_seat_state(blocked=blocked, physical_state=physical,
                    booking_state=booking), 'BLOCKED' if blocked else expected[(physical, booking)])

    def test_invalid_inputs_do_not_silently_become_available(self):
        for params in [dict(blocked='false', physical_state='EMPTY', booking_state='FREE'),
                       dict(blocked=False, physical_state='BROKEN', booking_state='FREE'),
                       dict(blocked=False, physical_state='EMPTY', booking_state='PAID'),
                       dict(blocked=False, physical_state=None, booking_state='RESERVED')]:
            with self.assertRaises(ValueError):
                reconcile_seat_state(**params)


@override_settings(OCCUPANCY_STALE_AFTER_SECONDS=60, OCCUPANCY_MIN_CONFIDENCE=Decimal('0.70'))
class ReconciliationIntegrationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(email='reconcile@example.com', name='Passenger', password='test-pass')
        cls.vehicle = Vehicle.objects.create(vehicle_code='CV-BUS', registration_number='CV-01', capacity=40)
        cls.route = Route.objects.create(name='CV route', origin='Campus', destination='City')
        cls.now = timezone.now()
        cls.trip = Trip.objects.create(vehicle=cls.vehicle, route=cls.route, departure_time=cls.now,
            expected_arrival_time=cls.now+timedelta(hours=1), fare=65)
        cls.seat = Seat.objects.create(vehicle=cls.vehicle, seat_code='A1', row=1, column=1)
        cls.pi = Device.objects.create(vehicle=cls.vehicle, device_type='RASPBERRY_PI', device_identifier='CV-PI')

    def event(self, state='OCCUPIED', age=1, confidence='0.96', **kwargs):
        return OccupancyEvent.objects.create(vehicle=self.vehicle, seat=self.seat, device=self.pi,
            timestamp=self.now-timedelta(seconds=age), received_at=self.now,
            model_version='seat-yolo-v0.1', physical_state=state, confidence=confidence, **kwargs)

    def state(self):
        with self.assertNumQueries(1):
            return get_trip_seat_states(self.trip)[0]

    def test_fresh_occupied_overrides_active_booking_and_manual_block_wins(self):
        self.event()
        Booking.objects.create(trip=self.trip, seat=self.seat, passenger=self.user)
        self.assertEqual(self.state()['final_state'], 'OCCUPIED')
        self.assertEqual(self.state()['booking_state'], 'RESERVED')
        self.seat.blocked = True
        self.seat.save()
        self.assertEqual(self.state()['final_state'], 'BLOCKED')

    def test_latest_low_confidence_does_not_revive_older_observation(self):
        self.event(age=10)
        self.event(state='EMPTY', age=1, confidence='0.20')
        state = self.state()
        self.assertEqual(state['physical_state'], 'UNKNOWN')
        self.assertEqual(state['final_state'], 'AVAILABLE')
        Booking.objects.create(trip=self.trip, seat=self.seat, passenger=self.user)
        self.assertEqual(self.state()['final_state'], 'RESERVED')

    def test_stale_future_receipt_invalid_device_and_no_event_are_unknown(self):
        self.assertEqual(self.state()['physical_state'], 'UNKNOWN')
        event = self.event(age=120)
        self.assertEqual(self.state()['physical_state'], 'UNKNOWN')
        event.timestamp = self.now
        event.received_at = self.now+timedelta(hours=1)
        event.save()
        self.assertEqual(self.state()['physical_state'], 'UNKNOWN')
        event.received_at = self.now
        event.timestamp = self.now+timedelta(hours=1)
        event.save()
        self.assertEqual(self.state()['physical_state'], 'UNKNOWN')
        event.timestamp = self.now-timedelta(seconds=1)
        event.save()
        self.pi.active = False
        self.pi.save()
        self.assertEqual(self.state()['physical_state'], 'UNKNOWN')

    def test_capture_order_beats_out_of_order_receipt_and_threshold_is_inclusive(self):
        self.event(state='EMPTY', age=1, confidence='0.70')
        self.event(state='OCCUPIED', age=20)
        self.assertEqual(self.state()['physical_state'], 'EMPTY')
        self.assertEqual(self.state()['final_state'], 'AVAILABLE')

    def test_booking_rejects_current_occupied_but_unknown_does_not_erase_reservations(self):
        event = self.event()
        args = dict(passenger=self.user, trip_id=self.trip.pk, seat_id=self.seat.pk,
                    passenger_name='Passenger', phone='01712345678', payment_method='CASH')
        with self.assertRaises(SeatNotAvailable):
            create_booking(**args)
        self.assertFalse(Booking.objects.exists())
        event.confidence = Decimal('0.10')
        event.save()
        booking = create_booking(**args)
        self.assertEqual(booking.status, 'PENDING')
        self.assertEqual(self.state()['final_state'], 'RESERVED')

    def test_seat_queries_stay_bounded_for_larger_fleet_layout(self):
        for i in range(2, 15):
            seat = Seat.objects.create(vehicle=self.vehicle, seat_code=f'R{i}', row=i, column=1)
            OccupancyEvent.objects.create(vehicle=self.vehicle, seat=seat, device=self.pi,
                timestamp=self.now-timedelta(seconds=1), received_at=self.now,
                model_version='v1', physical_state='OCCUPIED', confidence='.90')
        with self.assertNumQueries(1):
            states = get_trip_seat_states(self.trip)
        self.assertEqual(len(states), 14)
        self.assertEqual(sum(s['final_state'] == 'OCCUPIED' for s in states), 13)
