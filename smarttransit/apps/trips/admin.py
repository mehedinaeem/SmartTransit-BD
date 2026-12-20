from django.contrib import admin

from .models import Trip


@admin.register(Trip)
class TripAdmin(admin.ModelAdmin):
    list_display = ("vehicle", "route", "departure_time", "expected_arrival_time", "status")
    list_filter = ("status",)
    search_fields = ("vehicle__vehicle_code", "route__name")
    autocomplete_fields = ("vehicle", "route", "next_stop")
    list_select_related = ("vehicle", "route")
    date_hierarchy = "departure_time"
