from django.contrib import admin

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
    # Key hashes and raw keys are deliberately absent from administration pages.
