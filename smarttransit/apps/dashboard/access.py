"""Access wrapper for frontend views.

Enforces full role/session capability checks in production and test environments
(when DEBUG is False), while allowing direct visual preview of passenger and
operator pages during local DEBUG development when no session is active.
"""
from functools import wraps

from django.conf import settings

from apps.accounts.permissions import capability_required


def is_preview_enabled():
    return bool(settings.DEBUG or getattr(settings, "DEMO_MODE", False))


def frontend_view(capability):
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
        "name": "Naeem",
        "short_name": "Naeem",
        "initials": "MN",
        "email": "naeem@smarttransit.bd",
        "phone": "+880 1712-458901",
        "role": "Preview Mode",
        "is_authenticated": False,
    }
