"""Passenger booking pages supporting both locked DB checkout and visual demo flow."""
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

from django.conf import settings
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from rest_framework.exceptions import APIException

from apps.accounts.permissions import Capability
from apps.dashboard.access import display_user_info, frontend_view, is_preview_enabled
from apps.dashboard.demo_data import get_demo_bus, get_demo_fleet
from apps.trips.models import Trip
from apps.trips.services import get_trip_seat_states
from apps.vehicles.models import Vehicle

from .forms import BookingSelectionForm, PassengerInformationForm, PrototypePaymentForm
from .models import Booking, generate_booking_reference
from .services import create_booking


PAYMENT_OPTIONS = [
    {"value": "BKASH", "label": "bKash", "subtitle": "Mobile wallet instant payment", "badge": "Popular"},
    {"value": "NAGAD", "label": "Nagad", "subtitle": "Digital mobile financial service", "badge": ""},
    {"value": "CARD", "label": "Card", "subtitle": "Visa, Mastercard, or DBBL Nexus", "badge": ""},
    {"value": "CASH", "label": "Cash", "subtitle": "Pay fare to conductor on boarding", "badge": ""},
]


def _trip(trip_id):
    return get_object_or_404(
        Trip.objects.select_related("vehicle", "route")
        .filter(vehicle__active=True, route__active=True)
        .exclude(vehicle__status=Vehicle.Status.RETIRED),
        pk=trip_id,
    )


def _demo_booking_view(request):
    user_info = display_user_info(request)
    trip_param = request.POST.get("trip_id") or request.GET.get("trip_id") or "1"
    seat_code = (request.POST.get("seat_code") or request.GET.get("seat") or "B3").upper()
    demo_bus = get_demo_bus(trip_param)
    error = None

    form_values = {
        "passenger_name": request.POST.get("passenger_name") or user_info["name"],
        "phone": request.POST.get("phone") or user_info["phone"],
        "email": request.POST.get("email") or user_info["email"],
        "payment_method": request.POST.get("payment_method") or "BKASH",
    }

    if request.method == "POST":
        name = (request.POST.get("passenger_name") or "").strip()
        phone = (request.POST.get("phone") or "").strip()
        email = (request.POST.get("email") or "").strip()
        payment = (request.POST.get("payment_method") or "BKASH").upper()
        if not name or not phone:
            error = "Please enter both passenger name and phone number."
        elif payment not in {"BKASH", "NAGAD", "CARD", "CASH"}:
            error = "Please select a valid payment method."
        else:
            ref = generate_booking_reference()
            payment_labels = {opt["value"]: opt["label"] for opt in PAYMENT_OPTIONS}
            demo_tickets = request.session.get("demo_tickets", [])
            demo_tickets.insert(
                0,
                {
                    "reference": ref,
                    "vehicle_code": demo_bus["vehicle_code"],
                    "origin": demo_bus["origin"],
                    "destination": demo_bus["destination"],
                    "route_name": demo_bus["route_name"],
                    "passenger_name": name,
                    "phone": phone,
                    "email": email,
                    "seat_code": seat_code,
                    "departure_time": demo_bus["departure_time"].isoformat(),
                    "fare": str(demo_bus["fare"]),
                    "status": "CONFIRMED",
                    "status_display": "Confirmed",
                    "badge_tone": "success",
                    "payment_method": payment_labels[payment],
                    "is_demo": True,
                },
            )
            request.session["demo_tickets"] = demo_tickets[:10]
            return redirect(reverse("dashboard:passenger-ticket", args=[ref]))

    trip_obj = SimpleNamespace(
        pk=demo_bus["trip_id"],
        vehicle=SimpleNamespace(vehicle_code=demo_bus["vehicle_code"]),
        route=SimpleNamespace(origin=demo_bus["origin"], destination=demo_bus["destination"], name=demo_bus["route_name"]),
        departure_time=demo_bus["departure_time"],
    )
    seat_obj = SimpleNamespace(seat_code=seat_code)
    return render(
        request,
        "passenger/booking.html",
        {
            "trip": trip_obj,
            "seat": seat_obj,
            "fare": f"{demo_bus['fare']:.0f}",
            "payment_options": PAYMENT_OPTIONS,
            "form_values": form_values,
            "error": error,
            "single_step_mode": True,
            "fleet_options": get_demo_fleet()[:4],
            "is_demo_data": True,
        },
    )


@never_cache
@require_http_methods(["GET", "HEAD", "POST"])
@frontend_view(Capability.BOOK_SEATS)
def booking_page(request):
    flows = request.session.get("booking_flows", {})
    flow_id = request.POST.get("flow") if request.method == "POST" else request.GET.get("flow")

    # If DB has no active trips (or user clicked directly into demo booking), show the complete visual booking page.
    if not flow_id and (request.POST.get("demo_booking") == "1" or not Trip.objects.exists()):
        if is_preview_enabled() or not request.GET.get("trip_id"):
            return _demo_booking_view(request)

    if not flow_id:
        if request.method == "POST":
            return HttpResponseBadRequest("Start by selecting a seat.")
        if not request.GET.get("trip_id") and not request.GET.get("seat_id"):
            if is_preview_enabled():
                return _demo_booking_view(request)
            return render(request, "passenger/booking_start.html")
        selection = BookingSelectionForm(request.GET)
        if not selection.is_valid():
            return render(
                request,
                "passenger/booking_start.html",
                {"error": "Choose a valid trip and seat."},
                status=400,
            )
        trip = _trip(selection.cleaned_data["trip_id"])
        seat = next(
            (s for s in get_trip_seat_states(trip) if s["seat_id"] == selection.cleaned_data["seat_id"]),
            None,
        )
        if (
            not seat
            or seat["final_state"] != "AVAILABLE"
            or trip.fare is None
            or trip.status not in [Trip.Status.SCHEDULED, Trip.Status.IN_PROGRESS]
            or trip.vehicle.status == Vehicle.Status.MAINTENANCE
        ):
            return render(
                request,
                "passenger/booking_start.html",
                {"error": "This trip or seat is no longer available for booking.", "trip": trip},
                status=409,
            )
        flow_id = str(uuid4())
        flows[flow_id] = {
            "owner_id": request.user.pk,
            "trip_id": trip.pk,
            "seat_id": seat["seat_id"],
            "fare": str(trip.fare),
            "stage": "passenger",
            "data": {},
        }
        while len(flows) > 5:
            flows.pop(next(iter(flows)))
        request.session["booking_flows"] = flows
        return redirect(reverse("dashboard:passenger-booking") + "?flow=" + flow_id)

    draft = flows.get(flow_id)
    if not draft or draft["owner_id"] != request.user.pk:
        return render(
            request,
            "passenger/booking_start.html",
            {"error": "This checkout has expired. Please select a seat again."},
            status=400,
        )
    if draft.get("reference"):
        booking = get_object_or_404(
            Booking.objects.select_related("trip__vehicle", "trip__route", "seat"),
            reference=draft["reference"],
            passenger=request.user,
        )
        return render(request, "passenger/booking_confirmation.html", {"booking": booking})

    trip = _trip(draft["trip_id"])
    seat = get_object_or_404(trip.vehicle.seats.all(), pk=draft["seat_id"])
    stage = draft["stage"]
    status, error = 200, None
    form = (
        PassengerInformationForm(
            initial=draft["data"]
            or {"passenger_name": request.user.name, "phone": request.user.phone, "email": request.user.email}
        )
        if stage == "passenger"
        else PrototypePaymentForm(initial=draft["data"])
        if stage == "payment"
        else None
    )

    if request.method == "POST":
        if request.POST.get("stage") != stage:
            return HttpResponseBadRequest("This checkout step has changed. Reload to continue.")
        if request.POST.get("action") == "back" and stage in ["payment", "review"]:
            draft["stage"] = "passenger" if stage == "payment" else "payment"
        elif stage == "passenger":
            form = PassengerInformationForm(request.POST)
            if form.is_valid():
                draft["data"].update(form.cleaned_data)
                draft["stage"] = "payment"
            else:
                status = 400
        elif stage == "payment":
            form = PrototypePaymentForm(request.POST)
            if form.is_valid():
                draft["data"].update(form.cleaned_data)
                draft["stage"] = "review"
            else:
                status = 400
        elif stage == "review":
            try:
                booking = create_booking(
                    passenger=request.user,
                    trip_id=trip.pk,
                    seat_id=seat.pk,
                    expected_fare=Decimal(draft["fare"]),
                    **draft["data"],
                )
                draft["reference"] = booking.reference
                draft["stage"] = "complete"
            except APIException as exc:
                detail = exc.detail
                error = (
                    str(detail.get("message", "This booking could not be completed. Please choose another seat."))
                    if isinstance(detail, dict)
                    else str(detail)
                )
                status = exc.status_code
                if isinstance(detail, dict) and str(detail.get("code")) == "FARE_CHANGED":
                    trip.refresh_from_db(fields=["fare"])
                    draft["fare"] = str(trip.fare)
        request.session["booking_flows"] = flows
        if status == 200:
            return redirect(reverse("dashboard:passenger-booking") + "?flow=" + flow_id)

    return render(
        request,
        "passenger/booking.html",
        {
            "trip": trip,
            "seat": seat,
            "draft": draft,
            "flow_id": flow_id,
            "stage": stage,
            "form": form,
            "fare": draft["fare"],
            "error": error,
            "payment_options": PAYMENT_OPTIONS,
            "single_step_mode": False,
            "is_demo_data": False,
        },
        status=status,
    )
