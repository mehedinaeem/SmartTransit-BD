"""Database-backed passenger map snapshots; no sample positions or occupancy."""
from datetime import timedelta

from django.conf import settings
from django.db.models import OuterRef, Prefetch, Subquery
from django.utils import timezone

from apps.routes.models import Stop
from apps.trips.models import Trip
from apps.vehicles.models import Vehicle, VehicleLocation
from apps.vehicles.realtime import vehicle_location_payload


def get_tracking_snapshot():
    now = timezone.now()
    latest = VehicleLocation.objects.filter(
        vehicle_id=OuterRef('pk'), gps_fix=True, received_at__lte=now,
        gps_timestamp__lte=now + timedelta(seconds=settings.GPS_FUTURE_TOLERANCE_SECONDS),
    ).order_by(
        '-gps_timestamp', '-received_at', '-id',
    )
    trips = Trip.objects.filter(
        status=Trip.Status.IN_PROGRESS, departure_time__lte=now, route__active=True,
    ).select_related('route').prefetch_related(
        Prefetch('route__stops', queryset=Stop.objects.order_by('sequence')),
    ).order_by('-departure_time', '-pk')
    vehicles = list(Vehicle.objects.filter(active=True).exclude(status=Vehicle.Status.RETIRED).annotate(
        latest_location_id=Subquery(latest.values('id')[:1]),
    ).prefetch_related(Prefetch('trips', queryset=trips, to_attr='tracking_trips')))
    samples = {sample.pk: sample for sample in VehicleLocation.objects.filter(
        pk__in=[vehicle.latest_location_id for vehicle in vehicles if vehicle.latest_location_id],
    )}
    buses = []
    for vehicle in vehicles:
        trip = vehicle.tracking_trips[0] if vehicle.tracking_trips else None
        route = None
        if trip:
            route = {
                'name': trip.route.name, 'origin': trip.route.origin,
                'destination': trip.route.destination,
                'stops': [{'name': stop.name, 'sequence': stop.sequence,
                           'latitude': stop.location.y, 'longitude': stop.location.x}
                          for stop in trip.route.stops.all()],
            }
        sample = samples.get(vehicle.latest_location_id)
        buses.append({'vehicle_id': vehicle.vehicle_code, 'route': route,
                      'available_seats': None, 'next_stop': None,
                      'position': vehicle_location_payload(sample, vehicle.vehicle_code) if sample else None})
    return {'buses': buses, 'stale_after_seconds': settings.GPS_STALE_AFTER_SECONDS,
            'server_time': now.isoformat(), 'tile_url': settings.MAP_TILE_URL,
            'tile_attribution': settings.MAP_TILE_ATTRIBUTION}
