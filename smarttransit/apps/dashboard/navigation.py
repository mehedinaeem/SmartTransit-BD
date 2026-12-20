"""Passenger navigation and honest availability notices for future features."""
from django.urls import reverse


FEATURE_NOTICES = {
    "routes": {"notice_title": "Routes", "notice_message": "Route browsing is not available yet. You can search the sample routes on Home."},
    "tickets": {"notice_title": "My Tickets", "notice_message": "Your tickets will appear here when ticket booking is available."},
    "booking": {"notice_title": "Book Ticket", "notice_message": "Ticket booking is not available yet. No reservations or payments can be made in this preview."},
}


def get_passenger_navigation(path):
    home = reverse("dashboard:passenger-home")
    profile = reverse("accounts:profile")
    return [
        {"label": "Home", "url": home, "icon": "home", "active": path == home},
        {"label": "Routes", "icon": "route", **FEATURE_NOTICES["routes"]},
        {"label": "Live", "icon": "map", "url": reverse("dashboard:passenger-live"), "active": path == reverse("dashboard:passenger-live")},
        {"label": "Tickets", "icon": "ticket", **FEATURE_NOTICES["tickets"]},
        {"label": "Profile", "url": profile, "icon": "user", "active": path == profile},
    ]


def get_passenger_quick_actions():
    return [
        {"label": "Live Tracking", "icon": "map", "url": reverse("dashboard:passenger-live")},
        {"label": "Book Ticket", "icon": "ticket", **FEATURE_NOTICES["booking"]},
        {"label": "My Tickets", "icon": "tickets", **FEATURE_NOTICES["tickets"]},
        {"label": "Routes", "icon": "route", **FEATURE_NOTICES["routes"]},
    ]
