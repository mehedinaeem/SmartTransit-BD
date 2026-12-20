from django.urls import path

from .views import passenger_home, passenger_live, passenger_live_snapshot

app_name = "dashboard"

urlpatterns = [
    path("app/", passenger_home, name="passenger-home"),
    path("app/live/", passenger_live, name="passenger-live"),
    path("app/live/snapshot/", passenger_live_snapshot, name="passenger-live-snapshot"),
]
