from django.urls import path

from .api.views import VehicleLocationIngestionView

app_name = "vehicles"

urlpatterns = [path("location/", VehicleLocationIngestionView.as_view(), name="location-ingest")]
