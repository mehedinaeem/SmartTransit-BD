"""After-commit authoritative change publication, snapshots and broker failure."""
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from django.db import transaction
from django.test import TestCase, override_settings
from django.utils import timezone
from redis.exceptions import ConnectionError as RedisConnectionError

from apps.bookings.models import Booking
from apps.occupancy.models import OccupancyEvent, TripSeatState
from apps.occupancy.services.ingestion import ingest_occupancy
from apps.occupancy.services.live_states import trip_snapshot
from apps.occupancy.serializers import OccupancyPacketSerializer
from apps.devices.models import Device
from apps.trips.services import get_trip_seat_states
from tests.channel_layers import IN_MEMORY_CHANNEL_LAYERS
from tests.test_bookings import BookingFixtures


@override_settings(CHANNEL_LAYERS=IN_MEMORY_CHANNEL_LAYERS)
class OccupancyPublicationTests(BookingFixtures, TestCase):
    def setUp(self):
        self.make_fixtures()
        self.pi = Device.objects.create(vehicle=self.vehicle, device_type='RASPBERRY_PI', device_identifier='PI-STREAM')
        trip_snapshot(self.trip.pk)  # Seed the available baseline without a broadcast.

    def capture(self):
        return self.captureOnCommitCallbacks(execute=True)

    def test_booking_sends_only_after_commit_with_public_fields(self):
        with patch('apps.occupancy.services.live_states.publish_seat_states') as publish:
            with self.capture():
                response = self.book()
                publish.assert_not_called()
            self.assertEqual(response.status_code, 201)
            publish.assert_called_once()
            payload = publish.call_args.args[0][0]
        self.assertEqual(payload, {
            'type': 'seat.state', 'vehicle_id': self.vehicle.vehicle_code, 'trip_id': str(self.trip.pk),
            'seat_id': 'A1', 'physical_state': 'UNKNOWN', 'booking_state': 'RESERVED',
            'final_state': 'RESERVED', 'confidence': None, 'revision': 2,
        })
        self.assertNotIn('passenger', payload)
        self.assertNotIn('reference', payload)

    def test_outer_rollback_has_no_projection_change_or_publication(self):
        with patch('apps.occupancy.services.live_states.publish_seat_states') as publish:
            with self.capture() as callbacks:
                with self.assertRaises(RuntimeError), transaction.atomic():
                    self.book()
                    raise RuntimeError('Rollback')
            self.assertEqual(callbacks, [])
            publish.assert_not_called()
        self.assertFalse(Booking.objects.exists())
        self.assertEqual(TripSeatState.objects.get().final_state, 'AVAILABLE')

    def test_cancellation_and_manual_block_changes_publish(self):
        booking = Booking.objects.create(trip=self.trip, seat=self.seat, passenger=self.passenger)
        with self.capture():
            trip_snapshot(self.trip.pk)
        with patch('apps.occupancy.services.live_states.publish_seat_states') as publish:
            with self.capture():
                booking.status = 'CANCELLED'
                booking.save()
            self.assertEqual(publish.call_args.args[0][0]['final_state'], 'AVAILABLE')
            with self.capture():
                self.seat.blocked = True
                self.seat.save()
            self.assertEqual(publish.call_args.args[0][0]['final_state'], 'BLOCKED')

    def test_inference_uses_reconciled_occupied_state_not_raw_packet(self):
        packet = {'vehicle_id': self.vehicle.vehicle_code, 'timestamp': timezone.now().isoformat(),
                  'model_version': 'v1', 'seats': [{'seat_id': 'A1', 'physical_state': 'OCCUPIED', 'confidence': .96}]}
        serializer = OccupancyPacketSerializer(data=packet)
        serializer.is_valid(raise_exception=True)
        with patch('apps.occupancy.services.live_states.publish_seat_states') as publish:
            with self.capture():
                ingest_occupancy(self.pi, serializer.validated_data)
                publish.assert_not_called()
            payload = publish.call_args.args[0][0]
            self.assertEqual(payload['physical_state'], 'OCCUPIED')
            self.assertEqual(payload['booking_state'], 'FREE')
            self.assertEqual(payload['final_state'], 'OCCUPIED')
            self.assertEqual(payload['confidence'], .96)
            publish.reset_mock()
            with self.capture():
                ingest_occupancy(self.pi, serializer.validated_data)
            publish.assert_not_called()

    def test_unchanged_final_state_does_not_emit_but_snapshot_metadata_advances(self):
        booking = Booking.objects.create(trip=self.trip, seat=self.seat, passenger=self.passenger)
        with self.capture():
            trip_snapshot(self.trip.pk)
        old_revision = TripSeatState.objects.get().revision
        with patch('apps.occupancy.services.live_states.publish_seat_states') as publish:
            with self.capture():
                booking.status = 'CONFIRMED'
                booking.save()
            publish.assert_not_called()
            with self.capture():
                OccupancyEvent.objects.create(vehicle=self.vehicle, device=self.pi, seat=self.seat,
                    timestamp=timezone.now(), physical_state='EMPTY', confidence='.96', model_version='v1')
            publish.assert_not_called()
        snapshot = trip_snapshot(self.trip.pk)
        self.assertEqual(snapshot['seats'][0]['physical_state'], 'EMPTY')
        self.assertEqual(snapshot['seats'][0]['final_state'], 'RESERVED')
        self.assertGreater(snapshot['seats'][0]['revision'], old_revision)

    def test_stale_observation_changes_resolved_state_on_server_refresh(self):
        now = timezone.now()
        event = OccupancyEvent.objects.create(vehicle=self.vehicle, device=self.pi, seat=self.seat,
            timestamp=now, physical_state='OCCUPIED', confidence='.99', model_version='v1')
        with self.capture():
            trip_snapshot(self.trip.pk)
        OccupancyEvent.objects.filter(pk=event.pk).update(timestamp=now-timedelta(hours=1))
        with patch('apps.occupancy.services.live_states.publish_seat_states') as publish:
            with self.capture():
                snapshot = trip_snapshot(self.trip.pk)
            self.assertEqual(snapshot['seats'][0]['physical_state'], 'UNKNOWN')
            self.assertEqual(publish.call_args.args[0][0]['final_state'], 'AVAILABLE')

    def test_snapshot_handles_missed_bulk_writes_and_query_count_is_bounded(self):
        for row in range(2, 12):
            from apps.vehicles.models import Seat
            Seat.objects.create(vehicle=self.vehicle, row=row, column=1, seat_code=f'R{row}')
        trip_snapshot(self.trip.pk)
        # Three domain reads plus the atomic block's savepoint/release.
        with self.assertNumQueries(5):
            snapshot = trip_snapshot(self.trip.pk)
        self.assertEqual(len(snapshot['seats']), 11)
        Booking.objects.create(trip=self.trip, seat=self.seat, passenger=self.passenger)
        self.assertEqual(trip_snapshot(self.trip.pk)['seats'][0]['final_state'], 'RESERVED')
        self.trip.status = 'CANCELLED'
        self.trip.save()
        self.assertFalse(trip_snapshot(self.trip.pk)['selection_enabled'])
        self.vehicle.active = False
        self.vehicle.save()
        self.assertIsNone(trip_snapshot(self.trip.pk))

    def test_broker_failure_does_not_undo_booking(self):
        layer = SimpleNamespace(group_send=AsyncMock(side_effect=RedisConnectionError('offline')))
        with patch('apps.occupancy.realtime.get_channel_layer', return_value=layer):
            with self.assertLogs('apps.occupancy.realtime', level='WARNING'):
                with self.capture():
                    response = self.book()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Booking.objects.count(), 1)
        self.assertEqual(get_trip_seat_states(self.trip)[0]['final_state'], 'RESERVED')
