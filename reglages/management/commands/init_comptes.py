"""
Premier démarrage : crée la clé des notifications, le compte admin et les trois opérateurs op01, op02 et op03
à partir de ADMIN_PASSWORD et OPERATEURS_PASSWORD (.env).
Les comptes qui existent déjà ne sont jamais modifiés.
"""
import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from incidents.models import Operator
from notifications.webpush import public_key


class Command(BaseCommand):
    help = "Crée admin, op01, op02 et op03 s'ils n'existent pas."

    def handle(self, *args, **options):
        public_key()  # crée la clé VAPID si elle n'existe pas
        User = get_user_model()
        mdp = os.getenv("ADMIN_PASSWORD", "")
        nom = os.getenv("ADMIN_USERNAME", "admin")
        if mdp and not User.objects.filter(is_superuser=True).exists():
            User.objects.create_superuser(nom, os.getenv("ADMIN_EMAIL", ""), mdp)
            print(f">>> Compte administrateur créé : {nom}")

        mdp = os.getenv("OPERATEURS_PASSWORD", "")
        if mdp and not Operator.objects.exists():
            for niveau in (1, 2, 3):
                login = f"op0{niveau}"
                if User.objects.filter(username=login).exists():
                    continue
                user = User.objects.create_user(login, password=mdp)
                Operator.objects.create(user=user, name=login, role="Opérateur", level=niveau)
                print(f">>> Opérateur créé : {login} (niveau {niveau})")
