from django.urls import path

from .views import TripSeatsView

app_name = 'trips'

urlpatterns = [
    path('<int:trip_id>/seats/', TripSeatsView.as_view(), name='seats'),
]
