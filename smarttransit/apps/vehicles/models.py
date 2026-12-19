"""Fleet assets and physical seat layouts."""
import uuid

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models.functions import Lower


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
