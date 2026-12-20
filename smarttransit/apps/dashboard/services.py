"""Passenger route and bus read services with bounded ORM queries."""
from datetime import timedelta

from django.conf import settings
from django.db.models import OuterRef, Prefetch, Subquery
from django.shortcuts import get_object_or_404
from django.utils import timezone

from apps.routes.models import Route, Stop
from apps.trips.models import Trip
from apps.vehicles.models import Vehicle, VehicleLocation


def public_vehicles():
    return Vehicle.objects.filter(active=True).exclude(status=Vehicle.Status.RETIRED)


def current_trips(now):
    return Trip.objects.filter(
        status=Trip.Status.IN_PROGRESS, departure_time__lte=now, route__active=True,
    ).order_by('-departure_time', '-pk')


def get_passenger_routes():
    """Three queries, independent of the number of routes, stops and buses."""
    now = timezone.now()
    latest_trip = current_trips(now).filter(vehicle_id=OuterRef('vehicle_id'))
    trips = current_trips(now).filter(
        vehicle__in=public_vehicles(), pk=Subquery(latest_trip.values('pk')[:1]),
    ).select_related('vehicle')
    return list(Route.objects.filter(active=True).prefetch_related(
        Prefetch('stops', queryset=Stop.objects.order_by('sequence')),
        Prefetch('trips', queryset=trips, to_attr='passenger_trips'),
    ))


def get_bus_details(vehicle_id):
    """Fetch one public bus, its current journey, ordered stops and latest fix."""
    now = timezone.now()
    latest = VehicleLocation.objects.filter(
        vehicle_id=OuterRef('pk'), gps_fix=True, received_at__lte=now,
        gps_timestamp__lte=now + timedelta(seconds=settings.GPS_FUTURE_TOLERANCE_SECONDS),
    ).order_by('-gps_timestamp', '-received_at', '-id')
    vehicle = get_object_or_404(public_vehicles().prefetch_related('seats').annotate(
        latest_speed=Subquery(latest.values('speed_kmh')[:1]),
        latest_timestamp=Subquery(latest.values('gps_timestamp')[:1]),
    ), pk=vehicle_id)
    trip = current_trips(now).filter(vehicle=vehicle).select_related(
        'route', 'next_stop',
    ).prefetch_related('route__stops').first()
    occupied = trip.occupied_seats if trip else None
    if occupied is not None and not 0 <= occupied <= vehicle.capacity:
        occupied = None
    next_stop = trip.next_stop if trip else None
    if next_stop and next_stop.route_id != trip.route_id:
        next_stop = None
    stops = list(trip.route.stops.all()) if trip else []
    progress = []
    for index, stop in enumerate(stops):
        label = 'Unavailable'
        if next_stop:
            if stop.sequence < next_stop.sequence:
                label = 'Completed'
            elif stop.pk == next_stop.pk:
                label = 'Next Stop'
            else:
                label = 'Upcoming'
        if index == len(stops) - 1:
            label = 'Destination' if not next_stop or stop.pk != next_stop.pk else 'Next Stop · Destination'
        progress.append({'name': stop.name, 'status': label})
    age = max(0, int((now - vehicle.latest_timestamp).total_seconds())) if vehicle.latest_timestamp else None
    return {
        'vehicle': vehicle, 'trip': trip, 'progress': progress,
        'progress_available': next_stop is not None,
        'occupied_seats': occupied,
        'available_seats': vehicle.capacity - occupied if occupied is not None else None,
        'gps_age_seconds': age,
        'gps_stale': age is not None and age >= settings.GPS_STALE_AFTER_SECONDS,
    }
