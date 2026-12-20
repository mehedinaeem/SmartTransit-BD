"""Passenger views backed by a replaceable data service."""
import logging
from urllib.parse import urlencode

from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from apps.accounts.permissions import Capability, capability_required

from .forms import DestinationSearchForm
from .navigation import get_passenger_quick_actions
from .services import NearbyBusesUnavailable, get_nearby_buses

logger = logging.getLogger(__name__)


@never_cache
@require_safe
@capability_required(Capability.VIEW_PUBLIC_TRANSPORT)
def passenger_home(request):
    form = DestinationSearchForm(request.GET)
    valid_search = form.is_valid()
    query = form.cleaned_data.get("q", "") if valid_search else ""
    home_url = reverse("dashboard:passenger-home")
    context = {
        "greeting": "Good morning,", "search_form": form, "search_query": query,
        "home_url": home_url,
        "retry_url": home_url + ("?" + urlencode({"q": query}) if query else ""),
        "quick_actions": get_passenger_quick_actions(),
        "nearby_state": "error" if not valid_search else "ready",
        "nearby_result": None,
        "error_title": "Check your search" if not valid_search else "Nearby buses couldn’t be loaded",
        "error_description": "Use 100 characters or fewer, then search again." if not valid_search else "Please try again in a moment.",
    }
    if valid_search:
        try:
            context["nearby_result"] = get_nearby_buses(query=query)
        except NearbyBusesUnavailable:
            logger.warning("Passenger nearby-bus provider unavailable")
            context["nearby_state"] = "error"
    fragment = (
        request.headers.get("HX-Request") == "true"
        and request.headers.get("HX-Target") == "nearby-bus-results"
    )
    template = "passenger/partials/nearby_buses.html" if fragment else "passenger/home.html"
    return render(request, template, context)


@never_cache
@require_safe
@capability_required(Capability.VIEW_PUBLIC_TRANSPORT)
def passenger_live(request):
    from .tracking import get_tracking_snapshot
    return render(request, 'passenger/live.html', {'tracking_data': get_tracking_snapshot()})


@never_cache
@require_safe
@capability_required(Capability.VIEW_PUBLIC_TRANSPORT)
def passenger_live_snapshot(request):
    from django.http import JsonResponse
    from .tracking import get_tracking_snapshot
    return JsonResponse(get_tracking_snapshot())
