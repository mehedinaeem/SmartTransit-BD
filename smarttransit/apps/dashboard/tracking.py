"""Database-backed passenger & operator live tracking snapshots."""
from datetime import timedelta

from django.conf import settings
from django.db.models import OuterRef, Prefetch, Subquery
from django.utils import timezone

from apps.routes.models import Stop
from apps.trips.models import Trip
from apps.vehicles.models import Vehicle, VehicleLocation
from apps.vehicles.realtime import vehicle_location_payload

MYMENSINGH_CENTER = [24.7471, 90.4203]


def get_tracking_snapshot():
    now = timezone.now()
    latest = VehicleLocation.objects.filter(
        vehicle_id=OuterRef("pk"),
        gps_fix=True,
        received_at__lte=now,
        gps_timestamp__lte=now + timedelta(seconds=settings.GPS_FUTURE_TOLERANCE_SECONDS),
    ).order_by("-gps_timestamp", "-received_at", "-id")

    trips = (
        Trip.objects.filter(
            status=Trip.Status.IN_PROGRESS,
            departure_time__lte=now,
            route__active=True,
        )
        .select_related("route", "next_stop")
        .prefetch_related(Prefetch("route__stops", queryset=Stop.objects.order_by("sequence")))
        .order_by("-departure_time", "-pk")
    )

    vehicles = list(
        Vehicle.objects.filter(active=True)
        .exclude(status=Vehicle.Status.RETIRED)
        .annotate(latest_location_id=Subquery(latest.values("id")[:1]))
        .prefetch_related(Prefetch("trips", queryset=trips, to_attr="tracking_trips"))
        .order_by("vehicle_code")
    )

    samples = {
        sample.pk: sample
        for sample in VehicleLocation.objects.filter(
            pk__in=[v.latest_location_id for v in vehicles if v.latest_location_id]
        )
    }

    buses = []
    for vehicle in vehicles:
        trip = vehicle.tracking_trips[0] if vehicle.tracking_trips else None
        route = None
        if trip:
            route = {
                "name": trip.route.name,
                "origin": trip.route.origin,
                "destination": trip.route.destination,
                "stops": [
                    {
                        "name": stop.name,
                        "sequence": stop.sequence,
                        "latitude": stop.location.y,
                        "longitude": stop.location.x,
                    }
                    for stop in trip.route.stops.all()
                ],
            }

        sample = samples.get(vehicle.latest_location_id)
        gps_age = max(0, int((now - sample.gps_timestamp).total_seconds())) if sample else None
        is_live = gps_age is not None and gps_age < settings.GPS_STALE_AFTER_SECONDS

        if sample is None or not is_live:
            op_status, status_label = "OFFLINE", "GPS Stale" if sample else "Waiting for GPS"
        elif float(sample.speed_kmh) < 1.0:
            op_status, status_label = "STOPPED", "Stopped"
        else:
            op_status, status_label = "ON_ROUTE", "On Route"

        occupied = trip.occupied_seats if (trip and trip.occupied_seats is not None) else None
        available = (
            max(0, vehicle.capacity - occupied)
            if (occupied is not None and 0 <= occupied <= vehicle.capacity)
            else None
        )

        buses.append({
            "vehicle_id": vehicle.vehicle_code,
            "trip_id": trip.pk if trip else None,
            "bus_url": f"/app/bus/{vehicle.vehicle_code}/",
            "registration": vehicle.registration_number,
            "status": op_status,
            "status_label": status_label,
            "eta_minutes": None,
            "capacity": vehicle.capacity,
            "occupied_seats": occupied,
            "available_seats": available,
            "next_stop": trip.next_stop.name if (trip and trip.next_stop) else None,
            "gnss": "3D Fix" if (sample and sample.gps_fix) else "No Fix",
            "satellites": sample.satellites if sample else None,
            "hdop": f"{sample.hdop:.2f}" if (sample and sample.hdop is not None) else "—",
            "route": route,
            "position": vehicle_location_payload(sample, vehicle.vehicle_code) if sample else None,
        })

    # Prioritize vehicles that have an active GPS position so live trackers appear first.
    buses.sort(key=lambda b: (b["position"] is None, b["vehicle_id"]))

    first_pos = next((b["position"] for b in buses if b["position"]), None)
    center = [first_pos["latitude"], first_pos["longitude"]] if first_pos else MYMENSINGH_CENTER

    return {
        "buses": buses,
        "center": center,
        "zoom": 14 if first_pos else 12,
        "stale_after_seconds": settings.GPS_STALE_AFTER_SECONDS,
        "server_time": now.isoformat(),
        "tile_url": settings.MAP_TILE_URL,
        "tile_attribution": settings.MAP_TILE_ATTRIBUTION,
        "is_demo_data": False,
    }
