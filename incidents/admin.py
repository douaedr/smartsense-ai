"""
/admin/ : l'administrateur gère uniquement les comptes (ici) et les réglages (app reglages).
Il n'a pas accès à l'application : voir dashboard/auth.py.
"""
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import Group

from .models import Operator

User = get_user_model()

admin.site.site_header = "SmartSense AI · Administration"
admin.site.site_title = "SmartSense AI"
admin.site.index_title = "Comptes et réglages"
admin.site.site_url = None  # pas de lien « Voir le site »

admin.site.unregister(Group)
admin.site.unregister(User)


class OperatorInline(admin.StackedInline):
    model = Operator
    fields = ("name", "role", "level", "email", "telegram_chat_id")
    can_delete = False
    extra = 1
    max_num = 1


@admin.register(User)
class CompteAdmin(UserAdmin):
    """Un compte = identifiant + mot de passe + profil opérateur (nom, rôle, niveau)."""
    inlines = [OperatorInline]
    list_display = ("username", "nom_operateur", "niveau", "is_active", "is_superuser", "last_login")
    list_filter = ("is_active", "is_superuser")
    list_select_related = ("operator",)
    search_fields = ("username", "operator__name")
    filter_horizontal = ()
    fieldsets = [
        (None, {"fields": ("username", "password")}),
        ("Statut", {"fields": ("is_active",),
                    "description": "Décocher « Actif » pour retirer un opérateur : il ne peut plus se connecter "
                                   "et n'est plus prévenu, mais ses actions restent dans le journal."}),
    ]

    @admin.display(description="Opérateur", ordering="operator__name")
    def nom_operateur(self, user):
        return user.operator.name if hasattr(user, "operator") else "—"

    @admin.display(description="Niveau", ordering="operator__level")
    def niveau(self, user):
        return user.operator.level if hasattr(user, "operator") else "—"

    def get_inlines(self, request, obj):
        return [] if obj and obj.is_staff else self.inlines
