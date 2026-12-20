"""Web pages, infrastructure endpoints, and versioned hardware APIs."""
from django.contrib import admin
from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path
from django.views.generic import RedirectView
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from .views import HealthView

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="dashboard:passenger-home", permanent=False), name="root-redirect"),
    path("admin/", admin.site.urls),
    path("", include("apps.accounts.urls")),
    path("", include("apps.dashboard.urls")),
    path("api/health/", HealthView.as_view(), name="health"),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/v1/vehicles/", include("apps.vehicles.urls")),
    path("api/v1/trips/", include("apps.trips.urls")),
    path("api/v1/bookings/", include("apps.bookings.urls")),
    path("api/v1/occupancy/", include("apps.occupancy.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
