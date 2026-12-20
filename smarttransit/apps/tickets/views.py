"""Passenger digital ticket views with real SVG QR code generation."""
from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace

from django.conf import settings
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from apps.accounts.permissions import Capability, capability_required
from apps.dashboard.access import display_user_info, is_preview_enabled
from apps.dashboard.demo_data import get_demo_tickets
from apps.trips.models import Trip

from .services import passenger_tickets, ticket_qr_svg


def _all_demo_tickets(request):
    user_info = display_user_info(request)
    items = []
    for raw in request.session.get("demo_tickets", []):
        parsed = dict(raw)
        try:
            parsed["departure_time"] = datetime.fromisoformat(parsed["departure_time"])
        except Exception:
            parsed["departure_time"] = timezone.now()
        parsed["fare"] = Decimal(str(parsed.get("fare", "40.00")))
        items.append(parsed)
    items.extend(get_demo_tickets(passenger_name=user_info["name"]))
    return items


def _demo_ticket_as_booking(data):
    return SimpleNamespace(
        reference=data["reference"],
        passenger_name=data["passenger_name"],
        phone=data.get("phone", ""),
        email=data.get("email", ""),
        fare=data["fare"],
        status=data["status"],
        get_status_display=lambda: data["status_display"],
        get_payment_method_display=lambda: data["payment_method"],
        badge_tone=data.get("badge_tone", "success"),
        trip=SimpleNamespace(
            vehicle_id=data["vehicle_code"],
            vehicle=SimpleNamespace(vehicle_code=data["vehicle_code"]),
            route=SimpleNamespace(
                origin=data["origin"],
                destination=data["destination"],
                name=data.get("route_name", ""),
            ),
            departure_time=data["departure_time"],
        ),
        seat=SimpleNamespace(seat_code=data["seat_code"]),
        is_demo=True,
    )


@never_cache
@require_safe
@capability_required(Capability.VIEW_OWN_TICKETS)
def tickets_page(request):
    qs = passenger_tickets(request.user)
    if qs.exists() or (Trip.objects.exists() and not is_preview_enabled() and not request.session.get("demo_tickets")):
        page = Paginator(qs, 20).get_page(request.GET.get("page"))
        return render(
            request,
            "passenger/tickets.html",
            {"page_obj": page, "is_demo_data": False},
        )

    demo_bookings = [_demo_ticket_as_booking(item) for item in _all_demo_tickets(request)]
    page = Paginator(demo_bookings, 20).get_page(request.GET.get("page"))
    return render(
        request,
        "passenger/tickets.html",
        {"page_obj": page, "is_demo_data": True},
    )


@never_cache
@require_safe
@capability_required(Capability.VIEW_OWN_TICKETS)
def ticket_detail(request, booking_reference):
    booking = passenger_tickets(request.user).filter(reference=booking_reference).first()
    if booking:
        return render(
            request,
            "passenger/ticket.html",
            {"booking": booking, "is_demo_data": False},
        )
    demo_match = next(
        (item for item in _all_demo_tickets(request) if item["reference"] == booking_reference),
        None,
    )
    if not demo_match:
        if Trip.objects.exists() and not is_preview_enabled():
            get_object_or_404(passenger_tickets(request.user), reference=booking_reference)
        demo_match = _all_demo_tickets(request)[0]
    booking = _demo_ticket_as_booking(demo_match)
    return render(
        request,
        "passenger/ticket.html",
        {"booking": booking, "is_demo_data": True},
    )


@never_cache
@require_safe
@capability_required(Capability.VIEW_OWN_TICKETS)
def ticket_qr(request, booking_reference):
    booking = passenger_tickets(request.user).filter(reference=booking_reference).first()
    if booking:
        ref = booking.reference
    elif Trip.objects.exists() and not is_preview_enabled() and not any(
        t.get("reference") == booking_reference for t in request.session.get("demo_tickets", [])
    ):
        booking = get_object_or_404(passenger_tickets(request.user), reference=booking_reference)
        ref = booking.reference
    else:
        ref = booking_reference
    response = HttpResponse(ticket_qr_svg(ref), content_type="image/svg+xml")
    response["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'; sandbox"
    response["X-Content-Type-Options"] = "nosniff"
    return response
