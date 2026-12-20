"""HTTP and origin-validated, session-authenticated WebSocket routing."""
import logging
import os

from channels.auth import AuthMiddlewareStack
from channels.routing import ProtocolTypeRouter, URLRouter
from channels.security.websocket import AllowedHostsOriginValidator
from django.core.asgi import get_asgi_application

default_settings = "config.settings.production" if os.getenv("RENDER") else "config.settings.development"
os.environ.setdefault("DJANGO_SETTINGS_MODULE", default_settings)
django_asgi_application = get_asgi_application()

if os.getenv("RENDER") and os.getenv("DJANGO_SUPERUSER_EMAIL") and os.getenv("DJANGO_SUPERUSER_PASSWORD"):
    try:
        from apps.accounts.bootstrap import bootstrap_admin_from_env

        bootstrap_admin_from_env()
    except Exception:
        logging.getLogger(__name__).exception("[SmartTransit] Startup admin bootstrap skipped due to error.")

# Import model-dependent consumers only after Django's app registry is ready.
from apps.vehicles.routing import websocket_urlpatterns  # noqa: E402
from apps.occupancy.routing import websocket_urlpatterns as occupancy_patterns  # noqa: E402

application = ProtocolTypeRouter({
    "http": django_asgi_application,
    "websocket": AllowedHostsOriginValidator(AuthMiddlewareStack(URLRouter(websocket_urlpatterns + occupancy_patterns))),
})
