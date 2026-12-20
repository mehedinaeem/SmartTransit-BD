"""Explicit local provisioning; never called automatically by the application."""
import secrets

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.views.decorators.debug import sensitive_variables

from apps.devices.models import Device


class Command(BaseCommand):
    help = "Rotate a device key and print its X-Device-Key value once. Store it securely."

    def add_arguments(self, parser):
        parser.add_argument("device_identifier")

    @sensitive_variables("raw_key", "credential")
    def handle(self, *args, **options):
        with transaction.atomic():
            try:
                device = Device.objects.select_for_update().get(device_identifier=options["device_identifier"])
            except Device.DoesNotExist:
                raise CommandError("Device not found. Create the vehicle and device in Django Admin first.") from None
            raw_key = secrets.token_urlsafe(32)
            device.set_key(raw_key)
            device.save(update_fields=["device_key_hash"])
            credential = f"{device.key_id}.{raw_key}"
        self.stdout.write(credential)
