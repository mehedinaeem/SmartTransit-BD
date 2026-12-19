from django.contrib import admin
from django.contrib.gis.admin import GISModelAdmin

from .models import Route, Stop


@admin.register(Route)
class RouteAdmin(admin.ModelAdmin):
    list_display = ("name", "origin", "destination", "active")
    list_filter = ("active",)
    search_fields = ("name", "origin", "destination")


@admin.register(Stop)
class StopAdmin(GISModelAdmin):
    list_display = ("name", "route", "sequence")
    search_fields = ("name", "route__name")
    autocomplete_fields = ("route",)
    list_select_related = ("route",)
    ordering = ("route", "sequence")
