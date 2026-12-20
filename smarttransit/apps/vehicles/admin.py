from django.contrib import admin

from .models import Seat, Vehicle, VehicleLocation


class SeatInline(admin.TabularInline):
    model = Seat
    extra = 0


@admin.register(Vehicle)
class VehicleAdmin(admin.ModelAdmin):
    list_display = ("vehicle_code", "registration_number", "capacity", "status", "active")
    list_filter = ("active", "status")
    search_fields = ("vehicle_code", "registration_number")
    readonly_fields = ("id", "created_at", "updated_at")
    inlines = (SeatInline,)


@admin.register(Seat)
class SeatAdmin(admin.ModelAdmin):
    list_display = ("seat_code", "vehicle", "row", "column", "blocked")
    list_filter = ("blocked",)
    search_fields = ("seat_code", "vehicle__vehicle_code", "vehicle__registration_number")
    autocomplete_fields = ("vehicle",)
    list_select_related = ("vehicle",)


@admin.register(VehicleLocation)
class VehicleLocationAdmin(admin.ModelAdmin):
    list_display = ("vehicle", "gps_timestamp", "received_at", "speed_kmh", "heading", "gps_fix")
    list_filter = ("gps_fix",)
    search_fields = ("vehicle__vehicle_code", "vehicle__registration_number")
    list_select_related = ("vehicle",)
    date_hierarchy = "gps_timestamp"
    readonly_fields = (
        "id", "vehicle", "device", "location", "speed_kmh", "heading", "satellites", "hdop",
        "gps_fix", "gps_timestamp", "received_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
