"""Navigation and shell context processors."""
from django.conf import settings
from django.contrib.auth.models import AnonymousUser
from django.urls import reverse

from apps.accounts.models import User
from apps.accounts.permissions import has_role

from .access import display_user_info, is_preview_enabled
from .navigation import get_operator_navigation, get_passenger_navigation


def navigation(request):
    user = getattr(request, "user", AnonymousUser())
    signed_in = user.is_authenticated and user.is_active
    preview_mode = is_preview_enabled() and not signed_in
    operator = has_role(user, User.Role.OPERATOR, User.Role.ADMIN) or preview_mode
    management = []
    if has_role(user, User.Role.ADMIN):
        management.append({
            "label": "Django Admin",
            "url": reverse("admin:index"),
            "icon": "settings",
            "active": request.path.startswith(reverse("admin:index")),
        })
    show_passenger_nav = signed_in or preview_mode
    in_operator = request.path.startswith("/operator/")
    return {
        "brand_url": (
            reverse("dashboard:operator-overview")
            if operator and in_operator
            else reverse("dashboard:passenger-home")
            if show_passenger_nav
            else reverse("accounts:login")
        ),
        "passenger_navigation": get_passenger_navigation(request.path) if show_passenger_nav else [],
        "operator_navigation": get_operator_navigation(request.path) if operator else [],
        "operator_management_navigation": management,
        "display_user": display_user_info(request),
        "can_access_operator": operator,
        "open_alert_count": None,
    }
