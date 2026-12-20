"""Provisioned hardware identity, separate from human user authentication."""
import uuid

from django.contrib.auth.hashers import check_password, make_password
from django.core.exceptions import ValidationError
from django.db import models


def unusable_device_key():
    return make_password(None)


class Device(models.Model):
    class DeviceType(models.TextChoices):
        GPS_TRACKER = "GPS_TRACKER", "GPS tracker"
        RASPBERRY_PI = "RASPBERRY_PI", "Raspberry Pi"

    vehicle = models.ForeignKey("vehicles.Vehicle", on_delete=models.PROTECT, related_name="devices")
    device_type = models.CharField(max_length=16, choices=DeviceType.choices)
    device_identifier = models.CharField(max_length=128, unique=True)
    key_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    device_key_hash = models.CharField(max_length=128, editable=False, default=unusable_device_key)
    active = models.BooleanField(default=True)
    last_seen = models.DateTimeField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["device_identifier"]
        indexes = [models.Index(fields=["active", "device_type"], name="device_active_type_idx")]
        constraints = [models.CheckConstraint(
            condition=models.Q(device_type__in=["GPS_TRACKER", "RASPBERRY_PI"]),
            name="device_type_valid",
        )]

    def set_key(self, raw_key):
        """Hash a provisioned key in memory; callers must explicitly save it."""
        if not isinstance(raw_key, str) or not 32 <= len(raw_key.strip()) <= 256:
            raise ValidationError("Use a securely generated device key of 32 to 256 characters.")
        self.device_key_hash = make_password(raw_key)

    def check_key(self, raw_key):
        if not self.active or not isinstance(raw_key, str) or not raw_key:
            return False
        return check_password(raw_key, self.device_key_hash)

    def __str__(self):
        return self.device_identifier
