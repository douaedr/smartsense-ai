from django.contrib import admin
from django.shortcuts import redirect
from django.urls import reverse

from .models import Reglages
from .services import get_reglages


@admin.register(Reglages)
class ReglagesAdmin(admin.ModelAdmin):
    fieldsets = [
        ("Seuils de température", {"fields": ("temp_min", "temp_max")}),
        ("Prise de mesure", {"fields": (("intervalle", "unite"),)}),
        (None, {"fields": ("modifie_le",)}),
    ]
    readonly_fields = ("modifie_le",)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        return redirect(reverse("admin:reglages_reglages_change", args=[get_reglages().pk]))
