"""Serialized reservation creation; prototype methods never initiate payments."""
from django.db import IntegrityError, transaction
from rest_framework.exceptions import APIException, NotFound, PermissionDenied, ValidationError

from apps.accounts.permissions import Capability, has_capability
from apps.trips.models import Trip
from apps.vehicles.models import Seat, Vehicle

from .models import Booking, generate_booking_reference
from apps.occupancy.services.observations import physical_state_for_seat
from apps.occupancy.states import PhysicalState


class SeatNotAvailable(APIException):
    status_code = 409
    default_detail = {'code': 'SEAT_NOT_AVAILABLE', 'message': 'This seat is no longer available.'}


class TripNotBookable(APIException):
    status_code = 409
    default_detail = {'code': 'TRIP_NOT_BOOKABLE', 'message': 'This trip is not available for booking.'}


class FareNotConfigured(APIException):
    status_code = 409
    default_detail = {'code': 'FARE_NOT_CONFIGURED', 'message': 'This trip does not have a configured fare.'}


class ReferenceUnavailable(APIException):
    status_code = 503
    default_detail = {'code': 'BOOKING_REFERENCE_UNAVAILABLE', 'message': 'Please try booking again.'}


class FareChanged(APIException):
    status_code = 409
    default_detail = {'code': 'FARE_CHANGED', 'message': 'The fare has changed. Please review it before booking.'}


@transaction.atomic
def create_booking(*, passenger, trip_id, seat_id, passenger_name, phone, payment_method, email='', expected_fare=None):
    if not has_capability(passenger, Capability.BOOK_SEATS):
        raise PermissionDenied('You cannot book seats.')
    # Lock eligibility records before the physical seat, consistently for all callers.
    # Trip-level serialization also protects cancellation/vehicle reassignment.
    try:
        trip = Trip.objects.select_related('vehicle', 'route').select_for_update(
            of=('self', 'vehicle', 'route'),
        ).get(pk=trip_id)
    except Trip.DoesNotExist:
        raise NotFound('Trip not found.') from None
    if (trip.status not in [Trip.Status.SCHEDULED, Trip.Status.IN_PROGRESS]
            or not trip.route.active or not trip.vehicle.active
            or trip.vehicle.status in [Vehicle.Status.RETIRED, Vehicle.Status.MAINTENANCE]):
        raise TripNotBookable()
    try:
        seat = Seat.objects.select_for_update().get(pk=seat_id, vehicle_id=trip.vehicle_id)
    except Seat.DoesNotExist:
        raise ValidationError({'seat_id': 'Seat does not belong to this trip.'}) from None
    if seat.blocked or Booking.objects.filter(
        trip_id=trip.pk, seat_id=seat.pk, status__in=Booking.ACTIVE_STATUSES,
    ).exists() or physical_state_for_seat(seat) == PhysicalState.OCCUPIED:
        raise SeatNotAvailable()
    if trip.fare is None:
        raise FareNotConfigured()
    if expected_fare is not None and trip.fare != expected_fare:
        raise FareChanged()
    for _ in range(5):
        try:
            # Savepoint lets a reference collision retry without breaking the outer transaction.
            with transaction.atomic():
                return Booking.objects.create(
                    trip=trip, seat=seat, passenger=passenger, status=Booking.Status.PENDING,
                    reference=generate_booking_reference(), passenger_name=passenger_name,
                    phone=phone, email=email, payment_method=payment_method, fare=trip.fare,
                )
        except IntegrityError as exc:
            constraint = getattr(getattr(exc.__cause__, 'diag', None), 'constraint_name', None)
            if constraint == 'booking_active_trip_seat_unique':
                raise SeatNotAvailable() from None
            if constraint != 'bookings_booking_reference_key':
                raise
    raise ReferenceUnavailable()
