from django.contrib import admin
from .models import OccupancyEvent


@admin.register(OccupancyEvent)
class OccupancyEventAdmin(admin.ModelAdmin):
    list_display = ('vehicle', 'seat', 'physical_state', 'confidence', 'model_version', 'timestamp', 'received_at')
    list_filter = ('physical_state', 'model_version')
    list_select_related = ('vehicle', 'seat', 'device')
    search_fields = ('vehicle__vehicle_code', 'seat__seat_code')
    readonly_fields = tuple(field.name for field in OccupancyEvent._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
