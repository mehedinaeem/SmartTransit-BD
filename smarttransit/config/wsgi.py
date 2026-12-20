"""WSGI entry point for HTTP-only servers."""
import logging
import os

from django.core.wsgi import get_wsgi_application

default_settings = "config.settings.production" if os.getenv("RENDER") else "config.settings.development"
os.environ.setdefault("DJANGO_SETTINGS_MODULE", default_settings)
application = get_wsgi_application()

if os.getenv("RENDER") and os.getenv("DJANGO_SUPERUSER_EMAIL") and os.getenv("DJANGO_SUPERUSER_PASSWORD"):
    try:
        from apps.accounts.bootstrap import bootstrap_admin_from_env

        bootstrap_admin_from_env()
    except Exception:
        logging.getLogger(__name__).exception("[SmartTransit] Startup admin bootstrap skipped due to error.")
