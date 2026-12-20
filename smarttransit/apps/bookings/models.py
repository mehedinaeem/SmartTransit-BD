"""Per-trip reservations and prototype payment choices; no payment processing."""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.crypto import get_random_string


def generate_booking_reference():
    suffix = get_random_string(5, allowed_chars='0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ')
    return f'STB-{timezone.localdate().year}-{suffix}'


class Booking(models.Model):
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        CONFIRMED = 'CONFIRMED', 'Confirmed'
        CANCELLED = 'CANCELLED', 'Cancelled'
        COMPLETED = 'COMPLETED', 'Completed'

    class PaymentMethod(models.TextChoices):
        BKASH = 'BKASH', 'bKash'
        NAGAD = 'NAGAD', 'Nagad'
        CARD = 'CARD', 'Card'
        CASH = 'CASH', 'Cash'

    ACTIVE_STATUSES = (Status.PENDING, Status.CONFIRMED)

    trip = models.ForeignKey('trips.Trip', on_delete=models.PROTECT, related_name='bookings')
    seat = models.ForeignKey('vehicles.Seat', on_delete=models.PROTECT, related_name='bookings')
    passenger = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='bookings')
    reference = models.CharField(max_length=14, unique=True, default=generate_booking_reference, editable=False)
    passenger_name = models.CharField(max_length=150, default='')
    phone = models.CharField(max_length=32, default='')
    email = models.EmailField(blank=True, default='')
    payment_method = models.CharField(max_length=8, choices=PaymentMethod.choices, null=True, blank=True)
    fare = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True,
                               validators=[MinValueValidator(0)])
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['trip', 'seat'], condition=models.Q(status__in=['PENDING', 'CONFIRMED']),
                name='booking_active_trip_seat_unique',
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=['PENDING', 'CONFIRMED', 'CANCELLED', 'COMPLETED']),
                name='booking_status_valid',
            ),
            models.CheckConstraint(
                condition=models.Q(payment_method__isnull=True) | models.Q(payment_method__in=['BKASH', 'NAGAD', 'CARD', 'CASH']),
                name='booking_payment_method_valid',
            ),
            models.CheckConstraint(
                condition=models.Q(fare__isnull=True) | models.Q(fare__gte=0),
                name='booking_fare_nonnegative',
            ),
        ]

    def clean(self):
        super().clean()
        if self.trip_id and self.seat_id and self.seat.vehicle_id != self.trip.vehicle_id:
            raise ValidationError({'seat': "The seat must belong to the trip's vehicle."})
