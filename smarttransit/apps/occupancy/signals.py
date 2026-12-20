"""Schedule source changes after commit; never publish uncommitted state."""
from django.db import transaction
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from apps.bookings.models import Booking
from apps.devices.models import Device
from apps.routes.models import Route
from apps.trips.models import Trip
from apps.vehicles.models import Seat, Vehicle
from .models import OccupancyEvent
from .services.live_states import public_trips, schedule_vehicle_reconciliation, trip_snapshot


@receiver(post_save, sender=Booking)
@receiver(post_delete, sender=Booking)
@receiver(post_save, sender=Trip)
def trip_changed(sender, instance, raw=False, **kwargs):
    if not raw:
        trip_id = instance.pk if sender is Trip else instance.trip_id
        transaction.on_commit(lambda: trip_snapshot(trip_id), robust=True)


@receiver(post_save, sender=Seat)
@receiver(post_delete, sender=Seat)
@receiver(post_save, sender=Device)
@receiver(post_save, sender=OccupancyEvent)
@receiver(post_delete, sender=OccupancyEvent)
@receiver(post_save, sender=Vehicle)
def vehicle_changed(sender, instance, raw=False, **kwargs):
    if not raw:
        schedule_vehicle_reconciliation(instance.pk if sender is Vehicle else instance.vehicle_id)


@receiver(post_save, sender=Route)
def route_changed(sender, instance, raw=False, **kwargs):
    if not raw:
        def refresh():
            for trip_id in public_trips().filter(route_id=instance.pk).values_list('pk', flat=True):
                trip_snapshot(trip_id)
        transaction.on_commit(refresh, robust=True)
