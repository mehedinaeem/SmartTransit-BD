from django.urls import path

from apps.bookings.pages import booking_page
from apps.tickets.views import ticket_detail, ticket_qr, tickets_page

from .views import (
    operator_alerts,
    operator_analytics,
    operator_bookings,
    operator_community,
    operator_devices,
    operator_fleet,
    operator_occupancy,
    operator_overview,
    operator_routes,
    operator_settings,
    operator_trips,
    operator_vehicles,
    passenger_bus,
    passenger_community,
    passenger_home,
    passenger_live,
    passenger_live_snapshot,
    passenger_routes,
    passenger_trip_seats,
)

app_name = "dashboard"

urlpatterns = [
    # Passenger frontend
    path("app/", passenger_home, name="passenger-home"),
    path("app/live/", passenger_live, name="passenger-live"),
    path("app/live/snapshot/", passenger_live_snapshot, name="passenger-live-snapshot"),
    path("app/routes/", passenger_routes, name="passenger-routes"),
    path("app/bus/<str:vehicle_id>/", passenger_bus, name="passenger-bus"),
    path("app/trip/<int:trip_id>/seats/", passenger_trip_seats, name="passenger-trip-seats"),
    path("app/booking/", booking_page, name="passenger-booking"),
    path("app/tickets/", tickets_page, name="passenger-tickets"),
    path("app/tickets/<str:booking_reference>/", ticket_detail, name="passenger-ticket"),
    path("app/tickets/<str:booking_reference>/qr/", ticket_qr, name="passenger-ticket-qr"),
    path("app/community/", passenger_community, name="passenger-community"),

    # Operator frontend
    path("operator/", operator_overview, name="operator-overview"),
    path("operator/fleet/", operator_fleet, name="operator-fleet"),
    path("operator/vehicles/", operator_vehicles, name="operator-vehicles"),
    path("operator/routes/", operator_routes, name="operator-routes"),
    path("operator/trips/", operator_trips, name="operator-trips"),
    path("operator/bookings/", operator_bookings, name="operator-bookings"),
    path("operator/occupancy/", operator_occupancy, name="operator-occupancy"),
    path("operator/analytics/", operator_analytics, name="operator-analytics"),
    path("operator/alerts/", operator_alerts, name="operator-alerts"),
    path("operator/community/", operator_community, name="operator-community"),
    path("operator/devices/", operator_devices, name="operator-devices"),
    path("operator/settings/", operator_settings, name="operator-settings"),
]
