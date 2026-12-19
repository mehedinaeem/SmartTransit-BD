"""Scheduled vehicle journeys; booking and dispatch services come later."""
from django.db import models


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

    class Meta:
        ordering = ["-departure_time", "-pk"]
        indexes = [
            models.Index(fields=["route", "departure_time"], name="trip_route_departure_idx"),
            models.Index(fields=["status", "departure_time"], name="trip_status_departure_idx"),
        ]
        constraints = [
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
