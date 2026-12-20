"""Fleet assets and physical seat layouts."""
import uuid
from decimal import Decimal

from django.contrib.gis.db.models import PointField
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone

from apps.routes.validators import validate_wgs84_point

from .validators import validate_aware_timestamp


class Vehicle(models.Model):
    class Status(models.TextChoices):
        AVAILABLE = "AVAILABLE", "Available"
        IN_SERVICE = "IN_SERVICE", "In service"
        MAINTENANCE = "MAINTENANCE", "Maintenance"
        RETIRED = "RETIRED", "Retired"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    vehicle_code = models.CharField(max_length=32)
    registration_number = models.CharField(max_length=64)
    capacity = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.AVAILABLE)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["vehicle_code"]
        indexes = [models.Index(fields=["active", "status"], name="vehicle_active_status_idx")]
        constraints = [
            models.UniqueConstraint(Lower("vehicle_code"), name="vehicle_code_ci_unique"),
            models.UniqueConstraint(Lower("registration_number"), name="vehicle_registration_ci_unique"),
            models.CheckConstraint(condition=models.Q(capacity__gte=1), name="vehicle_capacity_positive"),
            models.CheckConstraint(
                condition=models.Q(status__in=["AVAILABLE", "IN_SERVICE", "MAINTENANCE", "RETIRED"]),
                name="vehicle_status_valid",
            ),
        ]

    def __str__(self):
        return self.vehicle_code


class Seat(models.Model):
    vehicle = models.ForeignKey(Vehicle, on_delete=models.PROTECT, related_name="seats")
    seat_code = models.CharField(max_length=8)
    row = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    column = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    blocked = models.BooleanField(default=False)

    class Meta:
        ordering = ["vehicle_id", "row", "column"]
        constraints = [
            models.UniqueConstraint("vehicle", Lower("seat_code"), name="seat_vehicle_code_ci_unique"),
            models.UniqueConstraint(fields=["vehicle", "row", "column"], name="seat_vehicle_position_unique"),
            models.CheckConstraint(condition=models.Q(row__gte=1), name="seat_row_positive"),
            models.CheckConstraint(condition=models.Q(column__gte=1), name="seat_column_positive"),
        ]

    def __str__(self):
        return f"{self.vehicle.vehicle_code} / {self.seat_code}"


class VehicleLocation(models.Model):
    """A historical GNSS sample; device capture and server receipt are distinct."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # The vehicle-leading composite indexes cover foreign-key lookups too.
    vehicle = models.ForeignKey(
        Vehicle, on_delete=models.PROTECT, related_name="locations", db_index=False,
    )
    device = models.ForeignKey(
        "devices.Device", on_delete=models.PROTECT, related_name="vehicle_locations",
        null=True, blank=True, editable=False,
    )
    location = PointField(
        srid=4326, geography=True, spatial_index=True, validators=[validate_wgs84_point],
    )
    speed_kmh = models.DecimalField(
        max_digits=6, decimal_places=2, validators=[MinValueValidator(Decimal("0"))],
    )
    heading = models.DecimalField(
        max_digits=5, decimal_places=2,
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("359.99"))],
    )
    satellites = models.PositiveSmallIntegerField(null=True, blank=True)
    hdop = models.DecimalField(
        max_digits=6, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(Decimal("0"))],
    )
    gps_fix = models.BooleanField(default=False)
    gps_timestamp = models.DateTimeField(
        db_index=True, validators=[validate_aware_timestamp],
        help_text="Capture time reported by the GNSS hardware, including its UTC offset.",
    )
    received_at = models.DateTimeField(
        default=timezone.now, editable=False, db_index=True, validators=[validate_aware_timestamp],
        help_text="Server-controlled packet receipt time; never copied from GNSS time.",
    )

    class Meta:
        ordering = ["-gps_timestamp", "-received_at", "-id"]
        indexes = [
            models.Index(
                fields=["vehicle", "-gps_timestamp", "-received_at", "-id"],
                name="gps_vehicle_latest_idx",
            ),
            models.Index(
                fields=["vehicle", "-gps_timestamp", "-received_at", "-id"],
                condition=models.Q(gps_fix=True), name="gps_vehicle_fix_latest_idx",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["device", "gps_timestamp"], condition=models.Q(device__isnull=False),
                name="gps_device_capture_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(speed_kmh__gte=0, speed_kmh__lte=Decimal("9999.99")),
                name="gps_speed_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(heading__gte=0, heading__lt=360), name="gps_heading_valid",
            ),
            models.CheckConstraint(
                condition=(models.Q(hdop__isnull=True)
                           | models.Q(hdop__gte=0, hdop__lte=Decimal("9999.99"))),
                name="gps_hdop_valid",
            ),
        ]

    def __str__(self):
        return f"{self.vehicle_id} / {self.gps_timestamp}"
