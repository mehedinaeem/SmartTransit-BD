"""Radius filtering, latest-sample selection, and distance ordering in PostGIS."""
from datetime import timedelta

from django.conf import settings
from django.contrib.gis.db.models.functions import Distance
from django.contrib.gis.geos import Point
from django.contrib.gis.measure import D
from django.db.models import OuterRef, Q, Subquery
from django.utils import timezone

from apps.routes.models import Route
from apps.trips.models import Trip
from .models import Vehicle, VehicleLocation

RESULT_LIMIT = 100


def find_nearby_vehicles(*, latitude, longitude, radius_km=5, route_id=None, q=''):
    now = timezone.now()
    future_limit = now + timedelta(seconds=settings.GPS_FUTURE_TOLERANCE_SECONDS)
    point = Point(longitude, latitude, srid=4326)
    # Correlated index lookup prevents an older nearby sample representing a bus
    # whose latest position is elsewhere (or whose newest sample has no fix).
    latest = VehicleLocation.objects.filter(
        vehicle_id=OuterRef('vehicle_id'), received_at__lte=now, gps_timestamp__lte=future_limit,
    ).order_by('-gps_timestamp', '-received_at', '-id').values('pk')[:1]
    trip = Trip.objects.filter(
        vehicle_id=OuterRef('vehicle_id'), status=Trip.Status.IN_PROGRESS,
        departure_time__lte=now, route__active=True,
    ).order_by('-departure_time', '-pk')
    rows = VehicleLocation.objects.filter(
        vehicle__active=True, gps_fix=True, received_at__lte=now,
        gps_timestamp__gt=now-timedelta(seconds=settings.GPS_STALE_AFTER_SECONDS),
        gps_timestamp__lte=future_limit,
        location__dwithin=(point, D(km=radius_km)),
        pk=Subquery(latest),
    ).exclude(vehicle__status=Vehicle.Status.RETIRED).annotate(
        current_route_id=Subquery(trip.values('route_id')[:1]),
    )
    if route_id is not None:
        rows = rows.filter(current_route_id=route_id)
    if q:
        matching_routes = Route.objects.filter(
            Q(name__icontains=q) | Q(origin__icontains=q) | Q(destination__icontains=q),
        ).values('pk')
        rows = rows.filter(Q(vehicle__vehicle_code__icontains=q) | Q(current_route_id__in=matching_routes))
    rows = list(rows.annotate(distance=Distance('location', point, spheroid=True)).select_related('vehicle').order_by(
        'distance', 'vehicle__vehicle_code', 'pk',
    )[:RESULT_LIMIT+1])
    truncated = len(rows) > RESULT_LIMIT
    rows = rows[:RESULT_LIMIT]
    routes = Route.objects.in_bulk({row.current_route_id for row in rows if row.current_route_id is not None})
    results = []
    for row in rows:
        route = routes.get(row.current_route_id)
        results.append({
            'vehicle_id': row.vehicle.vehicle_code,
            'route': {'id': route.pk, 'name': route.name, 'origin': route.origin, 'destination': route.destination} if route else None,
            'latitude': row.location.y, 'longitude': row.location.x,
            'distance_km': round(row.distance.km, 3),
            'speed': float(row.speed_kmh), 'heading': float(row.heading),
            'available_seats': None,
            'last_update': row.gps_timestamp,
            'status': 'live',
        })
    return {'results': results, 'count': len(results), 'limit': RESULT_LIMIT, 'truncated': truncated,
            'server_time': now, 'stale_after_seconds': settings.GPS_STALE_AFTER_SECONDS}
