"""Create an initial ADMIN superuser from environment variables without hardcoding secrets.

Reads DJANGO_SUPERUSER_EMAIL, DJANGO_SUPERUSER_PASSWORD, and optional
DJANGO_SUPERUSER_NAME (default: 'admin'). Safe to run repeatedly on every deploy:
if the user already exists, does not overwrite their password unless
DJANGO_SUPERUSER_FORCE_UPDATE=true is explicitly set.
"""
import os

from django.core.management.base import BaseCommand

from apps.accounts.models import User


class Command(BaseCommand):
    help = "Idempotently ensure an initial ADMIN superuser exists when DJANGO_SUPERUSER_* env vars are set."

    def handle(self, *args, **options):
        email = os.environ.get("DJANGO_SUPERUSER_EMAIL", "").strip()
        password = os.environ.get("DJANGO_SUPERUSER_PASSWORD", "").strip()
        name = os.environ.get("DJANGO_SUPERUSER_NAME", "admin").strip() or "admin"
        force_update = os.environ.get("DJANGO_SUPERUSER_FORCE_UPDATE", "").strip().lower() in {
            "1", "true", "yes", "on",
        }

        if not email or not password:
            self.stdout.write("[SmartTransit] DJANGO_SUPERUSER_EMAIL/PASSWORD not set; skipping admin bootstrap.")
            return

        existing = User.objects.filter(email__iexact=email).first()
        if existing:
            if force_update or existing.role != User.Role.ADMIN:
                existing.name = name
                existing.role = User.Role.ADMIN
                existing.is_active = True
                if force_update:
                    existing.set_password(password)
                existing.save()
                self.stdout.write(f"[SmartTransit] Promoted/updated ADMIN account: {existing.email}")
            else:
                self.stdout.write(f"[SmartTransit] ADMIN account already exists: {existing.email}")
            return

        user = User.objects.create_superuser(email=email, name=name, password=password)
        self.stdout.write(f"[SmartTransit] Created ADMIN superuser: {user.email}")
