"""Role gates plus explicit ownership/scope checks for future transport views."""
from enum import StrEnum
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from rest_framework.permissions import BasePermission

from .models import User


class Capability(StrEnum):
    VIEW_PUBLIC_TRANSPORT = "view_public_transport"
    VIEW_OWN_PROFILE = "view_own_profile"
    BOOK_SEATS = "book_seats"
    VIEW_OWN_TICKETS = "view_own_tickets"
    SUBMIT_REPORTS = "submit_reports"
    VIEW_FLEET = "view_fleet"
    VIEW_GPS = "view_gps"
    MANAGE_ROUTES = "manage_routes"
    MANAGE_TRIPS = "manage_trips"
    VIEW_BOOKINGS = "view_bookings"
    MONITOR_OCCUPANCY = "monitor_occupancy"
    MANAGE_ALERTS = "manage_alerts"
    MODERATE_REPORTS = "moderate_reports"


ROLE_CAPABILITIES = {
    User.Role.PASSENGER: frozenset({
        Capability.VIEW_PUBLIC_TRANSPORT, Capability.VIEW_OWN_PROFILE,
        Capability.BOOK_SEATS, Capability.VIEW_OWN_TICKETS, Capability.SUBMIT_REPORTS,
    }),
    User.Role.OPERATOR: frozenset({
        Capability.VIEW_PUBLIC_TRANSPORT, Capability.VIEW_OWN_PROFILE,
        Capability.VIEW_FLEET, Capability.VIEW_GPS, Capability.MANAGE_ROUTES,
        Capability.MANAGE_TRIPS, Capability.VIEW_BOOKINGS, Capability.MONITOR_OCCUPANCY,
        Capability.MANAGE_ALERTS, Capability.MODERATE_REPORTS,
    }),
    User.Role.ADMIN: frozenset(Capability),
}


def has_role(user, *roles):
    """Exact role check; inactive or anonymous users have no account access."""
    return bool(user.is_authenticated and user.is_active and user.role in roles)


def has_capability(user, capability):
    """A view/action gate, not an ownership or route/trip scope grant."""
    if not user.is_authenticated or not user.is_active:
        return False
    return capability in ROLE_CAPABILITIES.get(user.role, frozenset())


def can_access_object(user, capability, *, owner_id=None, permitted_operator_ids=()):
    """Callers must obtain ownership and scope from trusted server-side records.

    Never accept owner_id or permitted_operator_ids as an authorization grant
    directly from request parameters. Missing ownership/scope denies access.
    """
    if not has_capability(user, capability):
        return False
    if has_role(user, User.Role.ADMIN):
        return True
    if capability in {Capability.VIEW_OWN_TICKETS, Capability.VIEW_OWN_PROFILE}:
        return user.pk is not None and user.pk == owner_id
    if capability in {Capability.MANAGE_ROUTES, Capability.MANAGE_TRIPS}:
        return user.pk is not None and user.pk in permitted_operator_ids
    return True


def capability_required(capability):
    """Redirect anonymous web requests; return 403 for forbidden signed-in users."""
    def decorator(view):
        @login_required
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if not has_capability(request.user, capability):
                raise PermissionDenied
            return view(request, *args, **kwargs)
        return wrapped
    return decorator


class IsOperatorOrAdmin(BasePermission):
    """DRF action gate; route/trip views must additionally enforce object scopes."""
    def has_permission(self, request, view):
        return has_role(request.user, User.Role.OPERATOR, User.Role.ADMIN)


class IsAdmin(BasePermission):
    def has_permission(self, request, view):
        return has_role(request.user, User.Role.ADMIN)


class HasCapability(BasePermission):
    """DRF gate with fail-closed ownership/scope checking on object retrieval.

    Set view.required_capability. For scoped actions, implement
    view.get_permission_context(obj) using trusted database relationships.
    List endpoints must also filter their querysets to the caller's scope.
    """
    def has_permission(self, request, view):
        return has_capability(request.user, getattr(view, "required_capability", None))

    def has_object_permission(self, request, view, obj):
        context_getter = getattr(view, "get_permission_context", None)
        context = context_getter(obj) if callable(context_getter) else {}
        return can_access_object(
            request.user, getattr(view, "required_capability", None), **context
        )
