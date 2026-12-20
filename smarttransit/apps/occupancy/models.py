"""Inference metadata only: no passenger imagery, video, or arbitrary payloads."""
from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from .states import BookingState, PhysicalState, SeatState


class OccupancyEvent(models.Model):
    vehicle = models.ForeignKey('vehicles.Vehicle', on_delete=models.PROTECT, related_name='occupancy_events')
    device = models.ForeignKey('devices.Device', on_delete=models.PROTECT, related_name='occupancy_events')
    seat = models.ForeignKey('vehicles.Seat', on_delete=models.PROTECT, related_name='occupancy_events')
    timestamp = models.DateTimeField()
    received_at = models.DateTimeField(default=timezone.now, editable=False)
    model_version = models.CharField(max_length=100)
    physical_state = models.CharField(max_length=8, choices=PhysicalState.choices)
    confidence = models.DecimalField(max_digits=6, decimal_places=5,
        validators=[MinValueValidator(Decimal('0')), MaxValueValidator(Decimal('1'))])

    class Meta:
        ordering = ['-timestamp', '-received_at', '-pk']
        indexes = [models.Index(fields=['seat', '-timestamp', '-received_at', '-id'], name='occupancy_seat_latest_idx')]
        constraints = [
            models.UniqueConstraint(fields=['device', 'seat', 'timestamp'], name='occupancy_device_seat_time_unique'),
            models.CheckConstraint(condition=models.Q(physical_state__in=['EMPTY', 'OCCUPIED', 'UNKNOWN']), name='occupancy_physical_state_valid'),
            models.CheckConstraint(condition=models.Q(confidence__gte=0, confidence__lte=1), name='occupancy_confidence_valid'),
        ]


class TripSeatState(models.Model):
    """Versioned projection; inference and booking records remain authoritative."""
    trip = models.ForeignKey('trips.Trip', on_delete=models.CASCADE, related_name='seat_state_projections')
    seat = models.ForeignKey('vehicles.Seat', on_delete=models.CASCADE, related_name='state_projections')
    physical_state = models.CharField(max_length=8, choices=PhysicalState.choices)
    booking_state = models.CharField(max_length=8, choices=BookingState.choices)
    final_state = models.CharField(max_length=9, choices=SeatState.choices)
    confidence = models.DecimalField(max_digits=6, decimal_places=5, null=True)
    revision = models.PositiveBigIntegerField(default=1)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['trip', 'seat'], name='trip_seat_projection_unique')]
