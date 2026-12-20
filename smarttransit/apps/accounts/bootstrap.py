"""Idempotent admin bootstrap from DJANGO_SUPERUSER_* environment variables."""
import logging
import os

logger = logging.getLogger(__name__)


def bootstrap_admin_from_env():
    """Create or promote an ADMIN superuser when DJANGO_SUPERUSER_* env vars are set.

    Returns a short status message (never logs or returns any password).
    """
    email = os.environ.get("DJANGO_SUPERUSER_EMAIL", "").strip()
    password = os.environ.get("DJANGO_SUPERUSER_PASSWORD", "").strip()
    name = os.environ.get("DJANGO_SUPERUSER_NAME", "admin").strip() or "admin"

    if not email or not password:
        return None

    from .models import User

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
            msg = f"[SmartTransit] Updated ADMIN superuser: {existing.email}"
            logger.info(msg)
            return msg
        msg = f"[SmartTransit] ADMIN superuser already up to date: {existing.email}"
        logger.info(msg)
        return msg

    user = User.objects.create_superuser(email=email, name=name, password=password)
    msg = f"[SmartTransit] Created ADMIN superuser: {user.email}"
    logger.info(msg)
    return msg
