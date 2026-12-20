import secrets

from django.contrib import admin, messages

from .models import Device


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ("device_identifier", "vehicle", "device_type", "active", "last_seen")
    list_filter = ("active", "device_type")
    search_fields = ("device_identifier", "vehicle__vehicle_code")
    autocomplete_fields = ("vehicle",)
    list_select_related = ("vehicle",)
    readonly_fields = ("key_id", "last_seen", "created_at")
    fields = ("vehicle", "device_type", "device_identifier", "key_id", "active", "last_seen", "created_at")
    actions = ("rotate_device_key_action",)
    # Key hashes and raw keys are deliberately absent from administration forms/tables.

    @admin.action(description="Rotate / Generate X-Device-Key (shown once)")
    def rotate_device_key_action(self, request, queryset):
        if queryset.count() != 1:
            self.message_user(
                request,
                "Select exactly one device to generate its one-time X-Device-Key.",
                level=messages.WARNING,
            )
            return
        device = queryset.first()
        raw_key = secrets.token_urlsafe(32)
        device.set_key(raw_key)
        device.save(update_fields=["device_key_hash"])
        credential = f"{device.key_id}.{raw_key}"
        self.message_user(
            request,
            f"One-time X-Device-Key for {device.device_identifier} ({device.vehicle.vehicle_code}) — copy now, it will not be shown again: {credential}",
            level=messages.SUCCESS,
        )
