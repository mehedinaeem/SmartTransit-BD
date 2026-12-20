"""Management command wrapper around apps.accounts.bootstrap.bootstrap_admin_from_env."""
from django.core.management.base import BaseCommand

from apps.accounts.bootstrap import bootstrap_admin_from_env


class Command(BaseCommand):
    help = "Idempotently ensure an ADMIN superuser exists when DJANGO_SUPERUSER_* env vars are set."

    def handle(self, *args, **options):
        msg = bootstrap_admin_from_env()
        if msg:
            self.stdout.write(msg)
        else:
            self.stdout.write("[SmartTransit] DJANGO_SUPERUSER_EMAIL/PASSWORD not set; skipping admin bootstrap.")
