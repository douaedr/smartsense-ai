from django.contrib import admin

from .models import Incident, IncidentAck, Operator


@admin.register(Operator)
class OperatorAdmin(admin.ModelAdmin):
    list_display = ("name", "user", "role", "level", "is_manager", "active", "email")
    list_filter = ("level", "is_manager", "active")


class IncidentAckInline(admin.TabularInline):
    model = IncidentAck
    extra = 0


@admin.register(Incident)
class IncidentAdmin(admin.ModelAdmin):
    list_display = ("id", "status", "started_at", "ended_at", "alert_count", "level", "temp_max")
    list_filter = ("status",)
    inlines = [IncidentAckInline]
