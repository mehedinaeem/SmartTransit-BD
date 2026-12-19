from django.contrib import admin

from .models import Seat, Vehicle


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
