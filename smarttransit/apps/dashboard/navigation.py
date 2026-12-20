"""Navigation definitions for passenger and operator interfaces."""
from django.urls import reverse


def get_passenger_navigation(path):
    home = reverse("dashboard:passenger-home")
    routes = reverse("dashboard:passenger-routes")
    live = reverse("dashboard:passenger-live")
    tickets = reverse("dashboard:passenger-tickets")
    profile = reverse("accounts:profile")
    return [
        {"label": "Home", "url": home, "icon": "home", "active": path == home},
        {
            "label": "Routes",
            "icon": "route",
            "url": routes,
            "active": path == routes or path.startswith(("/app/bus/", "/app/trip/", "/app/booking/")),
        },
        {"label": "Live", "icon": "map", "url": live, "active": path == live},
        {"label": "Tickets", "icon": "ticket", "url": tickets, "active": path.startswith("/app/tickets/")},
        {"label": "Profile", "url": profile, "icon": "user", "active": path == profile},
    ]


def get_passenger_quick_actions():
    return [
        {"label": "Live Tracking", "icon": "map", "url": reverse("dashboard:passenger-live")},
        {"label": "Book Ticket", "icon": "ticket", "url": reverse("dashboard:passenger-booking")},
        {"label": "My Tickets", "icon": "tickets", "url": reverse("dashboard:passenger-tickets")},
        {"label": "Routes", "icon": "route", "url": reverse("dashboard:passenger-routes")},
    ]


def get_operator_navigation(path):
    entries = [
        ("Overview", "grid", "dashboard:operator-overview"),
        ("Live Fleet", "map", "dashboard:operator-fleet"),
        ("Vehicles", "bus", "dashboard:operator-vehicles"),
        ("Routes", "route", "dashboard:operator-routes"),
        ("Trips", "clock", "dashboard:operator-trips"),
        ("Bookings", "ticket", "dashboard:operator-bookings"),
        ("Seat Monitoring", "seat", "dashboard:operator-occupancy"),
        ("Analytics", "chart", "dashboard:operator-analytics"),
        ("Alerts", "warning", "dashboard:operator-alerts"),
        ("Community", "report", "dashboard:operator-community"),
        ("Devices", "device", "dashboard:operator-devices"),
        ("Settings", "settings", "dashboard:operator-settings"),
    ]
    items = []
    for label, icon, url_name in entries:
        url = reverse(url_name)
        active = path == url if url == reverse("dashboard:operator-overview") else path.startswith(url)
        items.append({"label": label, "icon": icon, "url": url, "active": active})
    return items
