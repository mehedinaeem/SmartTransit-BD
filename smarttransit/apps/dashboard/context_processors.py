"""Navigation for implemented URLs only; page views still enforce permissions."""
from django.contrib.auth.models import AnonymousUser
from django.urls import reverse

from apps.accounts.models import User
from apps.accounts.permissions import has_role

from .navigation import get_passenger_navigation


def navigation(request):
    user = getattr(request, "user", AnonymousUser())
    signed_in = user.is_authenticated and user.is_active
    profile_url = reverse("accounts:profile")
    profile_item = {
        "label": "Your profile", "url": profile_url, "icon": "user",
        "active": request.path == profile_url,
    }
    management = []
    if has_role(user, User.Role.ADMIN):
        management.append({
            "label": "Django Admin", "url": reverse("admin:index"), "icon": "settings",
            "active": request.path.startswith(reverse("admin:index")),
        })
    return {
        "brand_url": reverse("dashboard:passenger-home") if signed_in else reverse("accounts:login"),
        "passenger_navigation": get_passenger_navigation(request.path) if signed_in else [],
        "operator_navigation": [profile_item] if signed_in else [],
        "operator_management_navigation": management,
    }
