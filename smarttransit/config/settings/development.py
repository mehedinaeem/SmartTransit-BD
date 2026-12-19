"""Local development settings; never use this module for deployment."""
from .base import *  # noqa: F403
from .base import env_list, os

SECRET_KEY = os.getenv(
    "DJANGO_SECRET_KEY", "django-insecure-smarttransit-local-development-only"
)
DEBUG = True
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,[::1]")
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
