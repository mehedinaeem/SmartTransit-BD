"""Access wrappers for public browsing, authenticated booking, and operator views."""
from functools import wraps

from django.conf import settings
from django.core.exceptions import PermissionDenied

from apps.accounts.permissions import Capability, capability_required, has_capability


def is_preview_enabled():
    return bool(settings.DEBUG or getattr(settings, "DEMO_MODE", False))


def public_passenger_view(view_func):
    """Allow anonymous guests to browse public transit info (home, routes, live map, seats).

    Signed-in inactive users are still denied cleanly.
    """
    @wraps(view_func)
    def wrapped(request, *args, **kwargs):
        user = getattr(request, "user", None)
        if user and getattr(user, "is_authenticated", False):
            if not has_capability(user, Capability.VIEW_PUBLIC_TRANSPORT):
                raise PermissionDenied
        return view_func(request, *args, **kwargs)

    return wrapped


def frontend_view(capability):
    """Enforce role/session capabilities, with optional preview mode for operator demos."""
    def decorator(view_func):
        protected = capability_required(capability)(view_func)

        @wraps(view_func)
        def wrapped(request, *args, **kwargs):
            if is_preview_enabled() and not getattr(request.user, "is_authenticated", False):
                return view_func(request, *args, **kwargs)
            return protected(request, *args, **kwargs)

        return wrapped

    return decorator


def display_user_info(request):
    user = getattr(request, "user", None)
    if user and getattr(user, "is_authenticated", False):
        name = getattr(user, "name", "") or getattr(user, "email", "Passenger")
        short_name = name.split()[0] if name else "Passenger"
        initials = "".join(part[0].upper() for part in name.split()[:2]) or "ST"
        return {
            "name": name,
            "short_name": short_name,
            "initials": initials,
            "email": getattr(user, "email", ""),
            "phone": getattr(user, "phone", ""),
            "role": user.get_role_display() if hasattr(user, "get_role_display") else "Passenger",
            "is_authenticated": True,
        }
    return {
        "name": "Traveler",
        "short_name": "Traveler",
        "initials": "G",
        "email": "",
        "phone": "",
        "role": "Guest",
        "is_authenticated": False,
    }
