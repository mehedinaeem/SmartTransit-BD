from django.urls import path

from .consumers import VehicleLocationConsumer

websocket_urlpatterns = [
    path("ws/vehicles/", VehicleLocationConsumer.as_asgi()),
]
