"""Raspberry Pi metadata authentication, atomic ingestion and replay behavior."""
from copy import deepcopy
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.db import IntegrityError, transaction
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.devices.models import Device
from apps.occupancy.models import OccupancyEvent
from apps.occupancy.serializers import OccupancyPacketSerializer
from apps.occupancy.services.ingestion import ingest_occupancy
from apps.vehicles.models import Seat, Vehicle
from rest_framework.exceptions import AuthenticationFailed


class OccupancyIngestionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.vehicle = Vehicle.objects.create(vehicle_code='BUS-06', registration_number='OCC-06', capacity=40)
        cls.other = Vehicle.objects.create(vehicle_code='BUS-12', registration_number='OCC-12', capacity=40)
        cls.pi = Device.objects.create(vehicle=cls.vehicle, device_type='RASPBERRY_PI', device_identifier='PI-OCC-06')
        cls.raw_key = 'test-occupancy-key-long-enough-for-device'
        cls.pi.set_key(cls.raw_key)
        cls.pi.save()
        cls.credential = f'{cls.pi.key_id}.{cls.raw_key}'
        cls.seat1 = Seat.objects.create(vehicle=cls.vehicle, seat_code='A1', row=1, column=1)
        cls.seat2 = Seat.objects.create(vehicle=cls.vehicle, seat_code='A2', row=1, column=2)
        cls.other_seat = Seat.objects.create(vehicle=cls.other, seat_code='X1', row=1, column=1)

    def setUp(self):
        self.api = APIClient()
        self.now = timezone.now()
        self.url = reverse('occupancy:ingest')
        self.payload = {'vehicle_id': 'BUS-06', 'timestamp': (self.now-timedelta(seconds=3)).isoformat(),
            'model_version': 'seat-yolo-v0.1', 'seats': [
                {'seat_id': 'A1', 'physical_state': 'OCCUPIED', 'confidence': .96},
                {'seat_id': 'A2', 'physical_state': 'EMPTY', 'confidence': .92},
            ]}

    def post(self, payload=None, credential=None):
        return self.api.post(self.url, payload if payload is not None else self.payload, format='json',
                            HTTP_X_DEVICE_KEY=self.credential if credential is None else credential)

    def test_success_metadata_only_and_server_receipt(self):
        with patch('apps.occupancy.views.timezone.now', return_value=self.now):
            response = self.post()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['events_created'], 2)
        event = OccupancyEvent.objects.get(seat=self.seat1)
        self.assertEqual(event.physical_state, 'OCCUPIED')
        self.assertEqual(event.confidence, Decimal('.96'))
        self.assertEqual(event.model_version, 'seat-yolo-v0.1')
        self.assertEqual(event.received_at, self.now)
        self.assertEqual(event.device, self.pi)
        self.pi.refresh_from_db()
        self.assertEqual(self.pi.last_seen, self.now)
        self.assertIn('no-store', response['Cache-Control'])
        for field in ['device_key_hash', 'raw_key', 'image', 'video', 'password']:
            self.assertNotIn(field, response.content.decode())
        self.assertFalse(any(f.get_internal_type() in ['FileField', 'ImageField', 'JSONField'] for f in OccupancyEvent._meta.fields))

    def test_device_key_required_and_browser_session_cannot_ingest(self):
        for credential in ['', 'bad-key', f'{self.pi.key_id}.wrong-key-that-is-at-least-thirty-two']:
            self.assertEqual(self.post(credential=credential).status_code, 401)
        user = User.objects.create_user(email='cv-session@example.com', name='Passenger', password='testpass')
        self.api.force_login(user)
        self.assertEqual(self.post(credential='').status_code, 401)
        self.assertFalse(OccupancyEvent.objects.exists())

    def test_disabled_wrong_type_and_wrong_vehicle_devices_rejected(self):
        self.pi.active = False
        self.pi.save()
        self.assertEqual(self.post().status_code, 401)
        self.pi.active = True
        self.pi.device_type = 'GPS_TRACKER'
        self.pi.save()
        self.assertEqual(self.post().status_code, 403)
        self.pi.device_type = 'RASPBERRY_PI'
        self.pi.save()
        self.payload['vehicle_id'] = 'BUS-12'
        self.assertEqual(self.post().status_code, 403)
        self.payload['vehicle_id'] = 'MISSING'
        self.assertEqual(self.post().status_code, 403)
        self.assertFalse(OccupancyEvent.objects.exists())

    def test_invalid_seats_roll_back_entire_packet(self):
        for code in ['MISSING', 'X1']:
            self.payload['seats'][1]['seat_id'] = code
            self.assertEqual(self.post().status_code, 400)
            self.assertFalse(OccupancyEvent.objects.exists())
        self.pi.refresh_from_db()
        self.assertIsNone(self.pi.last_seen)

    def test_invalid_physical_states_confidence_empty_and_duplicate_seats(self):
        for state in ['AVAILABLE', 'RESERVED', 'INVALID', 'occupied']:
            payload = deepcopy(self.payload)
            payload['seats'][0]['physical_state'] = state
            self.assertEqual(self.post(payload).status_code, 400)
        for confidence in [-.1, 1.1, 'NaN', 'Infinity', True, None]:
            payload = deepcopy(self.payload)
            payload['seats'][0]['confidence'] = confidence
            self.assertEqual(self.post(payload).status_code, 400)
        for seats in [[], self.payload['seats'] + [self.payload['seats'][0]]]:
            payload = {**self.payload, 'seats': seats}
            self.assertEqual(self.post(payload).status_code, 400)
        self.assertFalse(OccupancyEvent.objects.exists())

    def test_confidence_boundaries_and_unknown_are_valid_metadata(self):
        self.payload['seats'][0].update(physical_state='UNKNOWN', confidence=0)
        self.payload['seats'][1]['confidence'] = 1
        self.assertEqual(self.post().status_code, 201)

    def test_timestamps_require_offset_and_reject_stale_or_excessively_future(self):
        for timestamp in ['not-a-date', self.now.replace(tzinfo=None).isoformat(),
                          (self.now-timedelta(hours=1)).isoformat(), (self.now+timedelta(hours=1)).isoformat()]:
            self.assertEqual(self.post({**self.payload, 'timestamp': timestamp}).status_code, 400)
        self.assertFalse(OccupancyEvent.objects.exists())

    def test_unknown_fields_and_media_are_not_accepted_or_stored(self):
        for field in ['image', 'video', 'frames', 'received_at']:
            self.assertEqual(self.post({**self.payload, field: 'not-stored'}).status_code, 400)
        payload = deepcopy(self.payload)
        payload['seats'][0]['image'] = 'not-stored'
        self.assertEqual(self.post(payload).status_code, 400)
        self.assertFalse(OccupancyEvent.objects.exists())

    def test_exact_retry_idempotent_changed_metadata_conflicts(self):
        self.assertEqual(self.post().status_code, 201)
        self.assertEqual(self.post().status_code, 200)
        self.assertEqual(OccupancyEvent.objects.count(), 2)
        for field, value in [('physical_state', 'EMPTY'), ('confidence', .10)]:
            payload = deepcopy(self.payload)
            payload['seats'][0][field] = value
            self.assertEqual(self.post(payload).status_code, 409)
        self.assertEqual(self.post({**self.payload, 'model_version': 'v2'}).status_code, 409)
        self.assertEqual(OccupancyEvent.objects.count(), 2)

    def test_nonactive_vehicle_and_mutating_methods(self):
        self.vehicle.active = False
        self.vehicle.save()
        self.assertEqual(self.post().status_code, 403)
        for method in ['get', 'put', 'patch', 'delete']:
            self.assertEqual(getattr(self.api, method)(self.url, HTTP_X_DEVICE_KEY=self.credential).status_code, 405)
        self.assertFalse(OccupancyEvent.objects.exists())

    def test_rotated_key_is_revalidated_inside_transaction(self):
        authenticated = Device.objects.get(pk=self.pi.pk)
        self.pi.set_key('rotated-test-key-that-is-long-enough-to-use')
        self.pi.save()
        serializer = OccupancyPacketSerializer(data=self.payload)
        serializer.is_valid(raise_exception=True)
        with self.assertRaises(AuthenticationFailed):
            ingest_occupancy(authenticated, serializer.validated_data)
        self.assertFalse(OccupancyEvent.objects.exists())

    def test_database_confidence_and_duplicate_constraints(self):
        self.post()
        event = OccupancyEvent.objects.first()
        with self.assertRaises(IntegrityError), transaction.atomic():
            OccupancyEvent.objects.filter(pk=event.pk).update(confidence='1.1')
        with self.assertRaises(IntegrityError), transaction.atomic():
            OccupancyEvent.objects.create(vehicle=event.vehicle, device=event.device, seat=event.seat,
                timestamp=event.timestamp, model_version='v1', physical_state='EMPTY', confidence='.9')


class OccupancyConcurrentRetryTests(TransactionTestCase):
    def test_simultaneous_retries_store_one_event(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from django.db import close_old_connections, connection, connections

        vehicle = Vehicle.objects.create(vehicle_code='PI-RACE', registration_number='PI-RACE', capacity=20)
        pi = Device.objects.create(vehicle=vehicle, device_type='RASPBERRY_PI', device_identifier='PI-RACE')
        raw_key = 'concurrent-test-occupancy-key-long-enough'
        pi.set_key(raw_key)
        pi.save()
        Seat.objects.create(vehicle=vehicle, seat_code='A1', row=1, column=1)
        packet = {'vehicle_id': vehicle.vehicle_code, 'timestamp': timezone.now().isoformat(),
                  'model_version': 'v1', 'seats': [{'seat_id': 'A1', 'physical_state': 'EMPTY', 'confidence': .99}]}
        barrier = Barrier(2)

        def send():
            close_old_connections()
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SET lock_timeout = '5s'")
                api = APIClient()
                barrier.wait(timeout=5)
                return api.post(reverse('occupancy:ingest'), packet, format='json',
                    HTTP_X_DEVICE_KEY=f'{pi.key_id}.{raw_key}').status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: send(), range(2)))
        self.assertEqual(sorted(results), [200, 201])
        self.assertEqual(OccupancyEvent.objects.count(), 1)
