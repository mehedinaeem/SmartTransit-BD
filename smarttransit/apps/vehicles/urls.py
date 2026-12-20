from django.urls import path

from .api.views import VehicleLocationIngestionView, NearbyVehiclesView

app_name = "vehicles"

urlpatterns = [
    path("location/", VehicleLocationIngestionView.as_view(), name="location-ingest"),
    path("nearby/", NearbyVehiclesView.as_view(), name="nearby"),
]
