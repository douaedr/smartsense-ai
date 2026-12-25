from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Operator


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def suivre_compte_actif(sender, instance, **kwargs):
    """Désactiver un compte dans /admin/ retire aussi l'opérateur de la chaîne d'escalade."""
    Operator.objects.filter(user=instance).update(active=instance.is_active)
