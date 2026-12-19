"""Celery wiring only; no business tasks are implemented."""
import os
from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.development")
app = Celery("smarttransit")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
