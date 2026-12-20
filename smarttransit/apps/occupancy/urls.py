from django.urls import path
from .views import OccupancyIngestionView

app_name = 'occupancy'
urlpatterns = [path('', OccupancyIngestionView.as_view(), name='ingest')]
