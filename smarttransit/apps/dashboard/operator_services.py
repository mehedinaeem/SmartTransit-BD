"""Read-only operations overview. No demo providers or inferred boarding counts."""
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.conf import settings
from django.db.models import Count, Max, OuterRef, Prefetch, Q, Subquery
from django.utils import timezone

from apps.bookings.models import Booking
from apps.occupancy.models import OccupancyEvent
from apps.occupancy.services.observations import annotate_observations
from apps.trips.models import Trip
from apps.vehicles.models import Seat, Vehicle, VehicleLocation

FLEET_PREVIEW_LIMIT = 6


def get_operator_overview(*, now=None):
    now = now or timezone.now()
    local_now = timezone.localtime(now)
    start = datetime.combine(local_now.date(), time.min, tzinfo=local_now.tzinfo)
    end = datetime.combine(local_now.date() + timedelta(days=1), time.min, tzinfo=local_now.tzinfo)
    serviceable = [Vehicle.Status.AVAILABLE, Vehicle.Status.IN_SERVICE]
    fleet = Vehicle.objects.aggregate(
        total=Count('pk'),
        active_count=Count('pk', filter=Q(active=True, status__in=serviceable)),
        available=Count('pk', filter=Q(status=Vehicle.Status.AVAILABLE)),
        in_service=Count('pk', filter=Q(status=Vehicle.Status.IN_SERVICE)),
        maintenance=Count('pk', filter=Q(status=Vehicle.Status.MAINTENANCE)),
        retired=Count('pk', filter=Q(status=Vehicle.Status.RETIRED)),
        disabled=Count('pk', filter=Q(active=False)),
    )
    fleet['active'] = fleet.pop('active_count')
    bookings = Booking.objects.aggregate(
        total=Count('pk'),
        today=Count('pk', filter=Q(created_at__gte=start, created_at__lt=end)),
    )
    known = Q(observed_state__in=['EMPTY', 'OCCUPIED'],
              observed_confidence__gte=Decimal(str(settings.OCCUPANCY_MIN_CONFIDENCE)),
              observed_at__gte=now-timedelta(seconds=settings.OCCUPANCY_STALE_AFTER_SECONDS))
    observed = list(annotate_observations(Seat.objects.filter(
        vehicle__active=True, vehicle__status__in=serviceable,
    ), now=now).values('vehicle_id', 'vehicle__capacity').annotate(
        configured=Count('pk'), known=Count('pk', filter=known),
        occupied=Count('pk', filter=known & Q(observed_state='OCCUPIED')),
    ))
    coverage = {item['vehicle_id']: item for item in observed}
    complete = [item for item in observed if item['configured'] == item['vehicle__capacity'] == item['known']]
    average = (sum(Decimal(item['occupied']) * 100 / item['known'] for item in complete) / len(complete)
               if complete else None)
    metrics = [
        {'label': 'Total Vehicles', 'value': fleet['total'] if fleet['total'] else None,
         'detail': 'All registered vehicles'},
        {'label': 'Active Vehicles', 'value': fleet['active'] if fleet['total'] else None,
         'detail': 'Enabled · available or in service'},
        {'label': 'Bookings Today', 'value': bookings['today'] if bookings['total'] else None,
         'detail': 'Created today · all statuses'},
        {'label': 'Passengers Today', 'value': None, 'detail': 'Boarding counts are not recorded'},
        {'label': 'Average Occupancy', 'value': average, 'percent': True,
         'detail': f'{len(complete)} fully observed vehicle' + ('s' if len(complete) != 1 else '')
                   if complete else 'Complete fresh seat coverage required'},
    ]

    latest_gps = VehicleLocation.objects.filter(
        vehicle_id=OuterRef('pk'), gps_fix=True, received_at__lte=now,
        gps_timestamp__lte=now+timedelta(seconds=settings.GPS_FUTURE_TOLERANCE_SECONDS),
    ).order_by('-gps_timestamp', '-received_at', '-id')
    current = Trip.objects.filter(status=Trip.Status.IN_PROGRESS, departure_time__lte=now,
                                  route__active=True).select_related('route').order_by('-departure_time', '-pk')[:1]
    preview = list(Vehicle.objects.exclude(status=Vehicle.Status.RETIRED).annotate(
        gps_timestamp=Subquery(latest_gps.values('gps_timestamp')[:1]),
        speed_kmh=Subquery(latest_gps.values('speed_kmh')[:1]),
    ).prefetch_related(Prefetch('trips', queryset=current, to_attr='overview_trips'))
      .order_by('-active', 'vehicle_code', 'pk')[:FLEET_PREVIEW_LIMIT])
    fleet_rows = []
    for vehicle in preview:
        age = max(0, int((now-vehicle.gps_timestamp).total_seconds())) if vehicle.gps_timestamp else None
        sample = coverage.get(vehicle.pk)
        fleet_rows.append({
            'vehicle': vehicle, 'trip': vehicle.overview_trips[0] if vehicle.overview_trips else None,
            'gps_age': age, 'gps_label': 'No GPS' if age is None else
                'Stale GPS' if age >= settings.GPS_STALE_AFTER_SECONDS else 'Live GPS',
            'gps_tone': 'muted' if age is None else 'warning' if age >= settings.GPS_STALE_AFTER_SECONDS else 'live',
            'coverage': sample,
            'occupancy': f"{sample['occupied']} / {vehicle.capacity}" if sample and
                sample['configured'] == vehicle.capacity == sample['known'] else None,
        })

    activity = []
    for booking in Booking.objects.filter(created_at__lte=now).select_related('trip__vehicle', 'seat').order_by('-created_at', '-pk')[:5]:
        activity.append({'at': booking.created_at, 'label': 'Booking recorded', 'icon': 'ticket',
                         'reference': booking.reference,
                         'detail': f'{booking.trip.vehicle.vehicle_code} · Seat {booking.seat.seat_code}',
                         'status': booking.get_status_display()})
    for model, label, icon in [(VehicleLocation, 'GPS sample received', 'pin'),
                               (OccupancyEvent, 'Seat inference received', 'seat')]:
        for receipt in model.objects.filter(received_at__lte=now).values('vehicle__vehicle_code').annotate(
            at=Max('received_at'),
        ).order_by('-at', 'vehicle__vehicle_code')[:3]:
            activity.append({'at': receipt['at'], 'label': label, 'icon': icon,
                             'reference': receipt['vehicle__vehicle_code'], 'detail': 'Device receipt', 'status': ''})
    activity.sort(key=lambda item: item['at'], reverse=True)
    status_rows = [
        {'label': 'Available', 'count': fleet['available'], 'tone': 'available'},
        {'label': 'In service', 'count': fleet['in_service'], 'tone': 'service'},
        {'label': 'Maintenance', 'count': fleet['maintenance'], 'tone': 'maintenance'},
        {'label': 'Retired', 'count': fleet['retired'], 'tone': 'retired'},
    ]
    return {
        'metrics': metrics, 'fleet': fleet, 'fleet_rows': fleet_rows, 'fleet_status': status_rows,
        'activity': activity[:6], 'as_of': now, 'today': local_now.date(),
        'preview_limit': FLEET_PREVIEW_LIMIT,
    }
