"""Ensure an ADMIN superuser matches DJANGO_SUPERUSER_* environment variables.

Reads DJANGO_SUPERUSER_EMAIL, DJANGO_SUPERUSER_PASSWORD, and optional
DJANGO_SUPERUSER_NAME (default: 'admin'). Whenever both email and password are
present in the environment, creates or promotes the user to ADMIN and syncs
their password. Remove DJANGO_SUPERUSER_PASSWORD from the environment once
bootstrapped to turn this command into a safe no-op.
"""
import os

from django.core.management.base import BaseCommand

from apps.accounts.models import User


class Command(BaseCommand):
    help = "Idempotently ensure an ADMIN superuser exists when DJANGO_SUPERUSER_* env vars are set."

    def handle(self, *args, **options):
        email = os.environ.get("DJANGO_SUPERUSER_EMAIL", "").strip()
        password = os.environ.get("DJANGO_SUPERUSER_PASSWORD", "").strip()
        name = os.environ.get("DJANGO_SUPERUSER_NAME", "admin").strip() or "admin"

        if not email or not password:
            self.stdout.write("[SmartTransit] DJANGO_SUPERUSER_EMAIL/PASSWORD not set; skipping admin bootstrap.")
            return

        existing = User.objects.filter(email__iexact=email).first()
        if existing:
            changed = False
            if existing.name != name:
                existing.name = name
                changed = True
            if existing.role != User.Role.ADMIN or not existing.is_staff or not existing.is_superuser:
                existing.role = User.Role.ADMIN
                changed = True
            if not existing.is_active:
                existing.is_active = True
                changed = True
            if not existing.check_password(password):
                existing.set_password(password)
                changed = True
            if changed:
                existing.save()
                self.stdout.write(f"[SmartTransit] Updated ADMIN superuser: {existing.email}")
            else:
                self.stdout.write(f"[SmartTransit] ADMIN superuser already up to date: {existing.email}")
            return

        user = User.objects.create_superuser(email=email, name=name, password=password)
        self.stdout.write(f"[SmartTransit] Created ADMIN superuser: {user.email}")
