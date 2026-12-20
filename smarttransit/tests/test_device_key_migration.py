"""Prove existing devices receive distinct public IDs without rotating secrets."""
import secrets
import uuid

from django.contrib.auth.hashers import make_password
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class DeviceKeyMigrationTests(TransactionTestCase):
    def test_legacy_devices_get_individual_ids_and_keep_existing_hashes(self):
        executor = MigrationExecutor(connection)
        latest = executor.loader.graph.leaf_nodes()

        def restore_latest():
            MigrationExecutor(connection).migrate(latest)

        self.addCleanup(restore_latest)
        old_targets = [("devices", "0001_initial"), ("vehicles", "0002_vehiclelocation")]
        executor.migrate(old_targets)
        old_apps = executor.loader.project_state(old_targets).apps
        Vehicle = old_apps.get_model("vehicles", "Vehicle")
        Device = old_apps.get_model("devices", "Device")
        vehicle = Vehicle.objects.create(vehicle_code="BUS-LEGACY", registration_number="LEGACY-01", capacity=40)
        old_hashes = {}
        for number in range(3):
            digest = make_password(secrets.token_urlsafe(32))
            device = Device.objects.create(
                vehicle=vehicle, device_identifier=f"LEGACY-{number}",
                device_type="GPS_TRACKER", device_key_hash=digest,
            )
            old_hashes[device.pk] = digest
        restore_latest()
        from apps.devices.models import Device as CurrentDevice
        devices = list(CurrentDevice.objects.filter(pk__in=old_hashes))
        self.assertEqual(len({device.key_id for device in devices}), 3)
        for device in devices:
            self.assertIsInstance(device.key_id, uuid.UUID)
            self.assertEqual(device.device_key_hash, old_hashes[device.pk])
