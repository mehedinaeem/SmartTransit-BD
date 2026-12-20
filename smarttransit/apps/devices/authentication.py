"""Indexed device-key authentication; independent of browser sessions."""
import uuid
from dataclasses import dataclass

from django.views.decorators.debug import sensitive_variables
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import BasePermission

from .models import Device


@dataclass(frozen=True)
class DevicePrincipal:
    device: Device
    is_authenticated = True
    is_anonymous = False
    is_staff = False
    is_superuser = False

    @property
    def pk(self):
        return self.device.pk

    @property
    def is_active(self):
        return self.device.active

    def get_username(self):
        return self.device.device_identifier


class DeviceKeyAuthentication(BaseAuthentication):
    """X-Device-Key: <public key_id UUID>.<high-entropy secret>."""

    @sensitive_variables("credential", "raw_key")
    def authenticate(self, request):
        credential = request.META.get("HTTP_X_DEVICE_KEY", "")
        if not credential:
            return None
        if len(credential) > 512:
            raise AuthenticationFailed("Invalid device key.")
        key_id, separator, raw_key = credential.partition(".")
        try:
            key_id = uuid.UUID(key_id)
        except (ValueError, AttributeError):
            raise AuthenticationFailed("Invalid device key.") from None
        if not separator or not 32 <= len(raw_key) <= 256:
            raise AuthenticationFailed("Invalid device key.")
        device = Device.objects.select_related("vehicle").filter(key_id=key_id).first()
        if device is None or not device.check_key(raw_key):
            raise AuthenticationFailed("Invalid device key.")
        # request.auth contains device metadata, never the submitted raw credential.
        return DevicePrincipal(device), device

    def authenticate_header(self, request):
        return 'DeviceKey realm="device-ingestion"'


class IsGPSDevice(BasePermission):
    message = "An active GPS tracker is required."

    def has_permission(self, request, view):
        return (
            isinstance(request.auth, Device) and request.auth.active
            and request.auth.device_type == Device.DeviceType.GPS_TRACKER
        )
