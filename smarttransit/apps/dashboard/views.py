"""Passenger and operator frontend views.

Queries real Django models first; when database tables have no records yet in
development, falls back to clearly labeled development/demo data so every page
can be visually reviewed and demonstrated end-to-end.
"""
from datetime import timedelta
from types import SimpleNamespace
from uuid import UUID

from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_safe

from apps.accounts.permissions import Capability, has_capability
from apps.bookings.models import Booking
from apps.devices.models import Device
from apps.occupancy.presentation import build_seat_layout
from apps.routes.models import Route
from apps.trips.models import Trip
from apps.trips.services import get_trip_seat_states
from apps.vehicles.models import Vehicle, VehicleLocation

from .access import display_user_info, frontend_view, public_passenger_view
from .demo_data import (
    COMMUNITY_CATEGORIES,
    ROUTE_STOPS,
    build_demo_seat_states,
    get_demo_alerts,
    get_demo_analytics,
    get_demo_bus,
    get_demo_community_updates,
    get_demo_devices,
    get_demo_fleet,
    get_demo_routes,
    get_demo_tracking_snapshot,
)
from .forms import DestinationSearchForm
from .navigation import get_passenger_quick_actions


def _greeting_for_now():
    hour = timezone.localtime(timezone.now()).hour
    if hour < 12:
        return "Good morning,"
    if hour < 17:
        return "Good afternoon,"
    return "Good evening,"


# =============================================================================
# PASSENGER VIEWS
# =============================================================================


@never_cache
@require_safe
@public_passenger_view
def passenger_home(request):
    from .tracking import get_tracking_snapshot

    form = DestinationSearchForm(request.GET)
    form.is_valid()
    query = (form.cleaned_data.get("q") or "").strip().lower()

    has_real_vehicles = Vehicle.objects.filter(active=True).exclude(status=Vehicle.Status.RETIRED).exists()
    is_demo_data = not has_real_vehicles

    if has_real_vehicles:
        snapshot = get_tracking_snapshot()
        all_buses = []
        for b in snapshot["buses"]:
            pos = b["position"]
            origin = b["route"]["origin"] if b["route"] else "Live GPS Tracker"
            destination = b["route"]["destination"] if b["route"] else b["registration"]
            route_name = b["route"]["name"] if b["route"] else "Real-time Telemetry"
            all_buses.append({
                "id": b["vehicle_id"],
                "trip_id": b["trip_id"] or 1,
                "vehicle_code": b["vehicle_id"],
                "route_name": route_name,
                "origin": origin,
                "destination": destination,
                "status_label": b["status_label"],
                "approach_label": b["status_label"],
                "badge_tone": "success" if b["status"] == "ON_ROUTE" else "info" if b["status"] == "STOPPED" else "warning",
                "distance_km": f"{round(pos['speed'])} km/h" if pos else "No GPS",
                "eta_minutes": b["eta_minutes"],
                "available_seats": b["available_seats"] if b["available_seats"] is not None else b["capacity"],
                "next_stop": b["next_stop"] or "",
                "is_live_gps": pos is not None,
            })
        if query:
            nearby_buses = [
                bus for bus in all_buses
                if query in bus["vehicle_code"].lower()
                or query in bus["origin"].lower()
                or query in bus["destination"].lower()
                or query in bus["route_name"].lower()
            ]
        else:
            nearby_buses = all_buses[:6]
    else:
        demo_buses = get_demo_fleet()[:3]
        if query:
            nearby_buses = [
                bus for bus in get_demo_fleet()
                if query in bus["vehicle_code"].lower()
                or query in bus["origin"].lower()
                or query in bus["destination"].lower()
                or query in bus["route_name"].lower()
                or query in bus["next_stop"].lower()
            ]
        else:
            nearby_buses = demo_buses

    user_info = display_user_info(request)
    return render(
        request,
        "passenger/home.html",
        {
            "greeting": "Good morning,",
            "time_greeting": _greeting_for_now(),
            "passenger_name": user_info["short_name"],
            "passenger_initials": user_info["initials"],
            "search_form": form,
            "search_query": form.cleaned_data.get("q") or "",
            "home_url": reverse("dashboard:passenger-home"),
            "quick_actions": get_passenger_quick_actions(),
            "nearby_buses": nearby_buses,
            "is_demo_data": is_demo_data,
        },
    )


@never_cache
@require_safe
@public_passenger_view
def passenger_live(request):
    from .tracking import get_tracking_snapshot

    snapshot = get_tracking_snapshot()
    is_demo_data = False
    if not snapshot["buses"]:
        snapshot = get_demo_tracking_snapshot()
        is_demo_data = True
    selected_bus_code = request.GET.get("bus") or (
        snapshot["buses"][0]["vehicle_id"] if snapshot["buses"] else ""
    )
    return render(
        request,
        "passenger/live.html",
        {
            "tracking_data": snapshot,
            "selected_bus_code": selected_bus_code,
            "is_demo_data": is_demo_data,
        },
    )


@never_cache
@require_safe
@public_passenger_view
def passenger_live_snapshot(request):
    from .tracking import get_tracking_snapshot

    snapshot = get_tracking_snapshot()
    if not snapshot["buses"]:
        snapshot = get_demo_tracking_snapshot()
    return JsonResponse(snapshot)


@never_cache
@require_safe
@public_passenger_view
def passenger_routes(request):
    from .services import get_passenger_routes

    query = (request.GET.get("q") or "").strip()
    origin_filter = (request.GET.get("origin") or "").strip()
    destination_filter = (request.GET.get("destination") or "").strip()

    db_routes = get_passenger_routes()
    is_demo_data = False

    if db_routes:
        routes_data = []
        for route in db_routes:
            stops = [stop.name for stop in route.stops.all()]
            buses = []
            total_avail = 0
            for trip in getattr(route, "passenger_trips", []):
                avail = (
                    max(0, trip.vehicle.capacity - trip.occupied_seats)
                    if trip.occupied_seats is not None
                    else None
                )
                if avail is not None:
                    total_avail += avail
                buses.append({
                    "id": str(trip.vehicle_id),
                    "trip_id": trip.pk,
                    "vehicle_code": trip.vehicle.vehicle_code,
                    "available_seats": avail,
                    "status_label": "On Route",
                    "fare": trip.fare,
                })
            routes_data.append({
                "id": route.pk,
                "code": f"RT-{route.pk:02d}",
                "name": route.name,
                "origin": route.origin,
                "destination": route.destination,
                "distance_km": "—",
                "duration": "Live schedule",
                "fare": buses[0]["fare"] if buses and buses[0]["fare"] is not None else None,
                "frequency": "Active",
                "status": "Active",
                "stops": stops,
                "buses": buses,
                "available_seats": total_avail if buses else 0,
            })
    else:
        routes_data = get_demo_routes()
        is_demo_data = True

    origins = sorted({r["origin"] for r in routes_data})
    destinations = sorted({r["destination"] for r in routes_data})

    filtered_routes = []
    q_lower = query.lower()
    for r in routes_data:
        if origin_filter and r["origin"].lower() != origin_filter.lower():
            continue
        if destination_filter and r["destination"].lower() != destination_filter.lower():
            continue
        if q_lower:
            haystack = " ".join([r["name"], r["origin"], r["destination"], *r["stops"]]).lower()
            if q_lower not in haystack:
                continue
        filtered_routes.append(r)

    return render(
        request,
        "passenger/routes.html",
        {
            "routes": filtered_routes,
            "origins": origins,
            "destinations": destinations,
            "query": query,
            "origin_filter": origin_filter,
            "destination_filter": destination_filter,
            "is_demo_data": is_demo_data,
        },
    )


@never_cache
@require_safe
@public_passenger_view
def passenger_bus(request, vehicle_id):
    from .services import get_bus_details

    # Try resolving real vehicle by UUID first, then by vehicle_code
    real_vehicle = None
    try:
        parsed_uuid = UUID(str(vehicle_id))
        real_vehicle = Vehicle.objects.filter(pk=parsed_uuid, active=True).exclude(
            status=Vehicle.Status.RETIRED
        ).first()
    except ValueError:
        real_vehicle = Vehicle.objects.filter(
            vehicle_code__iexact=str(vehicle_id), active=True
        ).exclude(status=Vehicle.Status.RETIRED).first()

    if real_vehicle:
        context = get_bus_details(real_vehicle.pk)
        context["is_demo_data"] = False
        context["eta_minutes"] = 6 if context["trip"] else None
        context["trip_id"] = context["trip"].pk if context["trip"] else 1
        return render(request, "passenger/bus.html", context)

    # Demo fallback
    demo = get_demo_bus(vehicle_id)
    vehicle_obj = SimpleNamespace(
        pk=demo["vehicle_code"],
        vehicle_code=demo["vehicle_code"],
        registration_number=demo["registration_number"],
        capacity=demo["capacity"],
        latest_speed=demo["speed_kmh"],
        latest_timestamp=demo["last_update"],
        get_status_display=lambda: demo["status_label"],
    )
    trip_obj = SimpleNamespace(
        pk=demo["trip_id"],
        route=SimpleNamespace(
            name=demo["route_name"],
            origin=demo["origin"],
            destination=demo["destination"],
        ),
        fare=demo["fare"],
        departure_time=demo["departure_time"],
    )
    return render(
        request,
        "passenger/bus.html",
        {
            "vehicle": vehicle_obj,
            "trip": trip_obj,
            "trip_id": demo["trip_id"],
            "eta_minutes": demo["eta_minutes"],
            "progress": demo["progress"],
            "progress_available": bool(demo["progress"]),
            "occupied_seats": demo["occupied_seats"],
            "available_seats": demo["available_seats"],
            "gps_age_seconds": demo["gps_age_seconds"],
            "gps_stale": demo["status"] == "OFFLINE",
            "status_label": demo["status_label"],
            "badge_tone": demo["badge_tone"],
            "next_stop": demo["next_stop"],
            "is_demo_data": True,
        },
    )


@never_cache
@require_safe
@public_passenger_view
def passenger_trip_seats(request, trip_id):
    real_trip = (
        Trip.objects.select_related("vehicle", "route")
        .filter(pk=trip_id, vehicle__active=True, route__active=True)
        .exclude(vehicle__status=Vehicle.Status.RETIRED)
        .first()
    )
    if real_trip:
        seat_states = get_trip_seat_states(real_trip)
        return render(
            request,
            "passenger/trip_seats.html",
            {
                "trip": real_trip,
                "seat_rows": build_seat_layout(seat_states),
                "selection_enabled": real_trip.status in [Trip.Status.SCHEDULED, Trip.Status.IN_PROGRESS],
                "default_fare": real_trip.fare,
                "preselected_seat": request.GET.get("seat", ""),
                "is_demo_data": False,
            },
        )

    demo = get_demo_bus(trip_id)
    seat_states = build_demo_seat_states(
        trip_id=demo["trip_id"],
        vehicle_code=demo["vehicle_code"],
        fare=demo["fare"],
        mode="passenger",
    )
    trip_obj = SimpleNamespace(
        pk=demo["trip_id"],
        vehicle_id=demo["vehicle_code"],
        vehicle=SimpleNamespace(vehicle_code=demo["vehicle_code"], capacity=demo["capacity"]),
        route=SimpleNamespace(
            name=demo["route_name"],
            origin=demo["origin"],
            destination=demo["destination"],
        ),
        departure_time=demo["departure_time"],
        fare=demo["fare"],
        get_status_display=lambda: "In progress",
    )
    counts = {
        "available": sum(1 for s in seat_states if s["final_state"] == "AVAILABLE"),
        "reserved": sum(1 for s in seat_states if s["final_state"] == "RESERVED"),
        "occupied": sum(1 for s in seat_states if s["final_state"] == "OCCUPIED"),
        "blocked": sum(1 for s in seat_states if s["final_state"] == "BLOCKED"),
    }
    return render(
        request,
        "passenger/trip_seats.html",
        {
            "trip": trip_obj,
            "seat_rows": build_seat_layout(seat_states),
            "seat_counts": counts,
            "selection_enabled": True,
            "default_fare": demo["fare"],
            "preselected_seat": request.GET.get("seat", "B3"),
            "is_demo_data": True,
        },
    )


@never_cache
@require_http_methods(["GET", "POST"])
@public_passenger_view
def passenger_community(request):
    tab = request.GET.get("tab", "updates")
    category_filter = (request.GET.get("category") or "").strip()
    submitted_reports = request.session.get("community_reports", [])
    report_submitted = False
    form_error = None

    if request.method == "POST":
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not has_capability(request.user, Capability.SUBMIT_REPORTS):
            raise PermissionDenied
        tab = "report"
        category = (request.POST.get("category") or "").strip()
        route = (request.POST.get("route") or "").strip()
        location = (request.POST.get("location") or "").strip()
        vehicle_code = (request.POST.get("vehicle_code") or "").strip()
        summary = (request.POST.get("summary") or "").strip()
        if category not in COMMUNITY_CATEGORIES or not summary:
            form_error = "Select a report category and describe the transit issue clearly."
        else:
            new_report = {
                "id": f"UPD-{200 + len(submitted_reports) + 1}",
                "category": category,
                "tone": "danger" if category in ("Safety", "Road Block") else "warning",
                "route": route or "Uttara → Mirpur 10",
                "location": location or "On corridor",
                "summary": summary[:400],
                "reported_at": timezone.now().isoformat(),
                "source": "Passenger Report (Session)",
                "status": "Submitted",
                "vehicle_code": vehicle_code or "—",
            }
            submitted_reports = [new_report, *submitted_reports][:10]
            request.session["community_reports"] = submitted_reports
            report_submitted = True
            tab = "updates"

    updates = []
    for item in submitted_reports:
        parsed = dict(item)
        parsed["reported_at"] = timezone.now()
        updates.append(parsed)
    updates.extend(get_demo_community_updates())

    if category_filter and category_filter in COMMUNITY_CATEGORIES:
        updates = [u for u in updates if u["category"] == category_filter]

    return render(
        request,
        "passenger/community.html",
        {
            "active_tab": tab if tab in ("updates", "report") else "updates",
            "categories": COMMUNITY_CATEGORIES,
            "category_filter": category_filter,
            "updates": updates,
            "routes": get_demo_routes(),
            "fleet": get_demo_fleet(),
            "report_submitted": report_submitted,
            "form_error": form_error,
            "is_demo_data": True,
        },
    )


# =============================================================================
# OPERATOR VIEWS
# =============================================================================


@never_cache
@require_safe
@frontend_view(Capability.VIEW_FLEET)
def operator_overview(request):
    from .operator_services import get_operator_overview
    from .tracking import get_tracking_snapshot

    overview = get_operator_overview()
    overview.update({
        'tracking_data': get_tracking_snapshot(),
        'is_demo_data': False,
    })
    return render(request, 'operator/overview.html', overview)



@never_cache
@require_safe
@frontend_view(Capability.VIEW_FLEET)
def operator_fleet(request):
    from .tracking import get_tracking_snapshot

    snapshot = get_tracking_snapshot()
    is_demo_data = False
    if not snapshot["buses"]:
        snapshot = get_demo_tracking_snapshot()
        is_demo_data = True
        fleet = get_demo_fleet()
    else:
        fleet = [
            {
                "vehicle_code": b["vehicle_id"],
                "origin": b["route"]["origin"] if b["route"] else "Live GPS",
                "destination": b["route"]["destination"] if b["route"] else b["registration"],
                "status": b["status"],
                "status_label": b["status_label"],
            }
            for b in snapshot["buses"]
        ]

    status_counts = {
        "ALL": len(snapshot["buses"]),
        "ON_ROUTE": sum(1 for b in snapshot["buses"] if b.get("status") == "ON_ROUTE"),
        "STOPPED": sum(1 for b in snapshot["buses"] if b.get("status") == "STOPPED"),
        "DELAYED": sum(1 for b in snapshot["buses"] if b.get("status") == "DELAYED"),
        "OFFLINE": sum(1 for b in snapshot["buses"] if b.get("status") == "OFFLINE"),
    }
    return render(
        request,
        "operator/fleet.html",
        {
            "tracking_data": snapshot,
            "fleet": fleet,
            "status_counts": status_counts,
            "selected_bus_code": request.GET.get("bus") or (snapshot["buses"][0]["vehicle_id"] if snapshot["buses"] else ""),
            "is_demo_data": is_demo_data,
        },
    )


@never_cache
@require_safe
@frontend_view(Capability.VIEW_FLEET)
def operator_vehicles(request):
    from django.db.models import OuterRef, Subquery

    query = (request.GET.get("q") or "").strip()
    status_filter = (request.GET.get("status") or "ALL").upper()
    route_filter = (request.GET.get("route") or "").strip()

    now = timezone.now()
    latest_gps = VehicleLocation.objects.filter(
        vehicle_id=OuterRef("pk"),
        gps_fix=True,
        received_at__lte=now,
    ).order_by("-gps_timestamp", "-received_at", "-id")

    db_vehicles = list(
        Vehicle.objects.all()
        .annotate(
            latest_speed=Subquery(latest_gps.values("speed_kmh")[:1]),
            latest_gps_ts=Subquery(latest_gps.values("gps_timestamp")[:1]),
        )
        .order_by("vehicle_code")
    )
    is_demo_data = False
    rows = []

    if db_vehicles:
        for v in db_vehicles:
            age = max(0, int((now - v.latest_gps_ts).total_seconds())) if v.latest_gps_ts else None
            gps_live = age is not None and age < settings.GPS_STALE_AFTER_SECONDS
            rows.append({
                "id": str(v.pk),
                "vehicle_code": v.vehicle_code,
                "registration_number": v.registration_number,
                "route": "Assigned in Trips",
                "status": "ON_ROUTE" if (gps_live and v.latest_speed and float(v.latest_speed) >= 1) else "STOPPED" if gps_live else "OFFLINE",
                "status_label": v.get_status_display(),
                "badge_tone": "success" if gps_live else "warning" if v.status == Vehicle.Status.MAINTENANCE else "neutral",
                "occupancy": f"— / {v.capacity}",
                "occupancy_pct": 0,
                "speed_kmh": round(float(v.latest_speed), 1) if v.latest_speed is not None else None,
                "gps_status": "Live" if gps_live else "Stale" if age is not None else "No GPS",
                "gps_tone": "success" if gps_live else "warning" if age is not None else "neutral",
                "last_update": v.latest_gps_ts or v.updated_at,
                "gps_age_seconds": age,
                "trip_id": 1,
            })
    else:
        is_demo_data = True
        for b in get_demo_fleet():
            rows.append({
                "id": b["vehicle_code"],
                "vehicle_code": b["vehicle_code"],
                "registration_number": b["registration_number"],
                "route": f"{b['origin']} → {b['destination']}",
                "status": b["status"],
                "status_label": b["status_label"],
                "badge_tone": b["badge_tone"],
                "occupancy": f"{b['occupied_seats']} / {b['capacity']}",
                "occupancy_pct": round(b["occupied_seats"] * 100 / b["capacity"]),
                "speed_kmh": b["speed_kmh"],
                "gps_status": b["gps_status"],
                "gps_tone": b["gps_tone"],
                "last_update": b["last_update"],
                "gps_age_seconds": b["gps_age_seconds"],
                "trip_id": b["trip_id"],
            })

    available_routes = sorted({r["route"] for r in rows})
    filtered = []
    q_lower = query.lower()
    for row in rows:
        if status_filter != "ALL" and row["status"] != status_filter:
            continue
        if route_filter and row["route"] != route_filter:
            continue
        if q_lower and q_lower not in f"{row['vehicle_code']} {row['registration_number']} {row['route']}".lower():
            continue
        filtered.append(row)

    paginator = Paginator(filtered, 10)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "operator/vehicles.html",
        {
            "page_obj": page_obj,
            "total_count": len(rows),
            "filtered_count": len(filtered),
            "query": query,
            "status_filter": status_filter,
            "route_filter": route_filter,
            "available_routes": available_routes,
            "is_demo_data": is_demo_data,
        },
    )


@never_cache
@require_safe
@frontend_view(Capability.MONITOR_OCCUPANCY)
def operator_occupancy(request):
    fleet = get_demo_fleet()
    selected_code = (request.GET.get("vehicle") or "BUS-06").upper()
    selected_bus = get_demo_bus(selected_code)

    seat_states = build_demo_seat_states(
        trip_id=selected_bus["trip_id"],
        vehicle_code=selected_bus["vehicle_code"],
        fare=selected_bus["fare"],
        mode="operator",
    )
    summary = {
        "total": len(seat_states),
        "occupied": sum(1 for s in seat_states if s["final_state"] == "OCCUPIED"),
        "reserved": sum(1 for s in seat_states if s["final_state"] == "RESERVED"),
        "available": sum(1 for s in seat_states if s["final_state"] == "AVAILABLE"),
        "blocked": sum(1 for s in seat_states if s["final_state"] == "BLOCKED"),
    }
    system_modules = [
        {"name": "CV Model", "status": "Training & Testing", "tone": "warning", "detail": "Seat bounding-box detection & occlusion validation on urban transport test feeds"},
        {"name": "Raspberry Pi", "status": "Integration In Progress", "tone": "info", "detail": "Edge inference node streaming signed payloads over MQTT/HTTPS"},
        {"name": "Backend", "status": "Connected", "tone": "success", "detail": "Django Channels WebSocket + PostgreSQL occupancy reconciliation active"},
    ]
    return render(
        request,
        "operator/occupancy.html",
        {
            "fleet": fleet,
            "selected_bus": selected_bus,
            "seat_rows": build_seat_layout(seat_states),
            "summary": summary,
            "system_modules": system_modules,
            "is_demo_data": not Vehicle.objects.exists(),
        },
    )


@never_cache
@require_safe
@frontend_view(Capability.VIEW_FLEET)
def operator_analytics(request):
    date_range = request.GET.get("range", "7d")
    show_empty = request.GET.get("state") == "empty"
    analytics_data = get_demo_analytics()
    if show_empty:
        analytics_data = {
            "has_data": False,
            "summary": [],
            "passengers_by_hour": {"labels": [], "values": []},
            "occupancy_by_route": {"labels": [], "values": []},
            "vehicle_utilization": {"labels": [], "values": []},
            "bookings_over_time": {"labels": [], "values": []},
            "popular_routes": [],
        }
    return render(
        request,
        "operator/analytics.html",
        {
            "analytics": analytics_data,
            "date_range": date_range,
            "is_demo_data": True,
        },
    )


@never_cache
@require_http_methods(["GET", "POST"])
@frontend_view(Capability.MANAGE_ALERTS)
def operator_alerts(request):
    status_overrides = request.session.get("operator_alert_statuses", {})
    if request.method == "POST":
        alert_id = request.POST.get("alert_id")
        new_status = request.POST.get("action")
        if alert_id and new_status in ("acknowledged", "resolved", "open"):
            status_overrides[alert_id] = new_status
            request.session["operator_alert_statuses"] = status_overrides
            return redirect(request.get_full_path())

    severity_filter = (request.GET.get("severity") or "all").lower()
    status_filter = (request.GET.get("status") or "all").lower()
    type_filter = (request.GET.get("type") or "all").lower()

    alerts = []
    for item in get_demo_alerts():
        record = dict(item)
        override = status_overrides.get(record["id"])
        if override:
            record["status_key"] = override
            record["status"] = override.title()
        alerts.append(record)

    counts = {
        "open": sum(1 for a in alerts if a["status_key"] == "open"),
        "acknowledged": sum(1 for a in alerts if a["status_key"] == "acknowledged"),
        "resolved": sum(1 for a in alerts if a["status_key"] == "resolved"),
        "critical": sum(1 for a in alerts if a["severity_key"] == "critical" and a["status_key"] != "resolved"),
    }

    filtered = []
    for a in alerts:
        if severity_filter != "all" and a["severity_key"] != severity_filter:
            continue
        if status_filter != "all" and a["status_key"] != status_filter:
            continue
        if type_filter != "all" and a["type"].lower() != type_filter:
            continue
        filtered.append(a)

    return render(
        request,
        "operator/alerts.html",
        {
            "alerts": filtered,
            "counts": counts,
            "severity_filter": severity_filter,
            "status_filter": status_filter,
            "type_filter": type_filter,
            "is_demo_data": True,
        },
    )


@never_cache
@require_safe
@frontend_view(Capability.MANAGE_ROUTES)
def operator_routes(request):
    db_routes = list(Route.objects.prefetch_related("stops").all())
    is_demo_data = not bool(db_routes)
    routes = get_demo_routes() if is_demo_data else [
        {
            "code": f"RT-{r.pk:02d}",
            "name": r.name,
            "origin": r.origin,
            "destination": r.destination,
            "stops": [s.name for s in r.stops.all()],
            "distance_km": "—",
            "duration": "—",
            "fare": None,
            "frequency": "Active" if r.active else "Inactive",
            "status": "Active" if r.active else "Inactive",
            "buses": [],
        }
        for r in db_routes
    ]
    return render(request, "operator/routes.html", {"routes": routes, "is_demo_data": is_demo_data})


@never_cache
@require_safe
@frontend_view(Capability.MANAGE_TRIPS)
def operator_trips(request):
    fleet = get_demo_fleet()
    return render(request, "operator/trips.html", {"trips": fleet, "is_demo_data": not Trip.objects.exists()})


@never_cache
@require_safe
@frontend_view(Capability.VIEW_BOOKINGS)
def operator_bookings(request):
    db_bookings = list(Booking.objects.select_related("trip__vehicle", "trip__route", "seat").order_by("-created_at")[:30])
    is_demo_data = not bool(db_bookings)
    now = timezone.now()
    demo_bookings = [
        {"reference": "STB-2026-84K2P", "passenger": "Naeem", "phone": "+880 1712-458901", "vehicle": "BUS-06", "route": "Uttara → Mirpur 10", "seat": "B3", "fare": "40.00", "payment": "bKash", "status": "Confirmed", "tone": "success", "created_at": now - timedelta(minutes=12)},
        {"reference": "STB-2026-83R7M", "passenger": "Rafiqul Islam", "phone": "+880 1819-330241", "vehicle": "BUS-12", "route": "Trishal → Mymensingh", "seat": "C2", "fare": "35.00", "payment": "Nagad", "status": "Confirmed", "tone": "success", "created_at": now - timedelta(minutes=26)},
        {"reference": "STB-2026-82L4T", "passenger": "Farhana Akter", "phone": "+880 1911-772109", "vehicle": "BUS-19", "route": "Mymensingh → Netrokona", "seat": "A4", "fare": "75.00", "payment": "Card", "status": "Pending", "tone": "warning", "created_at": now - timedelta(minutes=41)},
        {"reference": "STB-2026-80P9W", "passenger": "Tanvir Ahmed", "phone": "+880 1755-642190", "vehicle": "BUS-03", "route": "Uttara → Mirpur 10", "seat": "E1", "fare": "40.00", "payment": "Cash", "status": "Confirmed", "tone": "success", "created_at": now - timedelta(hours=1, minutes=5)},
    ]
    return render(
        request,
        "operator/bookings.html",
        {"db_bookings": db_bookings, "demo_bookings": demo_bookings, "is_demo_data": is_demo_data},
    )


@never_cache
@require_safe
@frontend_view(Capability.MODERATE_REPORTS)
def operator_community(request):
    return render(
        request,
        "operator/community.html",
        {"updates": get_demo_community_updates(), "categories": COMMUNITY_CATEGORIES, "is_demo_data": True},
    )


@never_cache
@require_safe
@frontend_view(Capability.VIEW_FLEET)
def operator_devices(request):
    db_devices = list(Device.objects.select_related("vehicle").all())
    is_demo_data = not bool(db_devices)
    return render(
        request,
        "operator/devices.html",
        {"db_devices": db_devices, "demo_devices": get_demo_devices(), "is_demo_data": is_demo_data},
    )


@never_cache
@require_safe
@frontend_view(Capability.VIEW_FLEET)
def operator_settings(request):
    return render(
        request,
        "operator/settings.html",
        {
            "gps_stale_after": settings.GPS_STALE_AFTER_SECONDS,
            "occupancy_stale_after": settings.OCCUPANCY_STALE_AFTER_SECONDS,
            "occupancy_min_confidence": int(settings.OCCUPANCY_MIN_CONFIDENCE * 100),
            "timezone_name": settings.TIME_ZONE,
        },
    )
