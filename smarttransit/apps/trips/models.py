"""Scheduled vehicle journeys, progress and optional per-seat fares."""
from django.db import models
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from decimal import Decimal


class Trip(models.Model):
    class Status(models.TextChoices):
        SCHEDULED = "SCHEDULED", "Scheduled"
        IN_PROGRESS = "IN_PROGRESS", "In progress"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    vehicle = models.ForeignKey("vehicles.Vehicle", on_delete=models.PROTECT, related_name="trips")
    route = models.ForeignKey("routes.Route", on_delete=models.PROTECT, related_name="trips")
    departure_time = models.DateTimeField()
    expected_arrival_time = models.DateTimeField()
    actual_arrival_time = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.SCHEDULED)
    occupied_seats = models.PositiveSmallIntegerField(null=True, blank=True)
    fare = models.DecimalField(
        max_digits=8, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(Decimal('0'))],
        help_text='Per-seat fare in BDT; blank means not configured.',
    )
    next_stop = models.ForeignKey(
        "routes.Stop", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="approaching_trips",
    )

    def clean(self):
        super().clean()
        if self.next_stop_id and self.next_stop.route_id != self.route_id:
            raise ValidationError({"next_stop": "The next stop must belong to this trip's route."})
        if (self.occupied_seats is not None and self.vehicle_id
                and self.occupied_seats > self.vehicle.capacity):
            raise ValidationError({"occupied_seats": "Occupancy cannot exceed vehicle capacity."})

    class Meta:
        ordering = ["-departure_time", "-pk"]
        indexes = [
            models.Index(fields=["route", "departure_time"], name="trip_route_departure_idx"),
            models.Index(fields=["status", "departure_time"], name="trip_status_departure_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(fare__isnull=True) | models.Q(fare__gte=0),
                name='trip_fare_nonnegative',
            ),
            models.UniqueConstraint(
                fields=["vehicle", "departure_time"], condition=~models.Q(status="CANCELLED"),
                name="trip_vehicle_departure_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(expected_arrival_time__gt=models.F("departure_time")),
                name="trip_expected_after_departure",
            ),
            models.CheckConstraint(
                condition=(models.Q(actual_arrival_time__isnull=True)
                           | models.Q(actual_arrival_time__gte=models.F("departure_time"))),
                name="trip_actual_after_departure",
            ),
            models.CheckConstraint(
                condition=(~models.Q(status="COMPLETED") | models.Q(actual_arrival_time__isnull=False)),
                name="trip_completed_has_arrival",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=["SCHEDULED", "IN_PROGRESS", "COMPLETED", "CANCELLED"]),
                name="trip_status_valid",
            ),
        ]

    def __str__(self):
        return f"{self.vehicle.vehicle_code} / {self.route.name} / {self.departure_time}"
