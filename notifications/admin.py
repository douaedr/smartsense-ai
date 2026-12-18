from django.contrib import admin

from .models import Alert, AlertDelivery


class AlertDeliveryInline(admin.TabularInline):
    model = AlertDelivery
    extra = 0
    readonly_fields = ("channel", "status", "error", "sent_at")


@admin.register(Alert)
class AlertAdmin(admin.ModelAdmin):
    list_display = ("created_at", "alert_type", "severity", "title", "temp", "hum")
    list_filter = ("alert_type", "severity")
    inlines = [AlertDeliveryInline]
