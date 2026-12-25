"""Accès aux réglages : seuils et intervalle. Tout le projet passe par ici."""
from django.db.models import Q

from .models import Reglages


def get_reglages():
    return Reglages.objects.get_or_create(pk=1)[0]


def hors_seuils(temp, r=None):
    """True si la température est au-dessus du seuil haut ou en dessous du seuil bas."""
    r = r or get_reglages()
    return temp > r.temp_max or (r.temp_min is not None and temp < r.temp_min)


def filtre_hors_seuils(r=None):
    """Même règle, pour un filtre sur le modèle Dht11."""
    r = r or get_reglages()
    q = Q(temp__gt=r.temp_max)
    return q | Q(temp__lt=r.temp_min) if r.temp_min is not None else q


def plage_texte(r=None):
    r = r or get_reglages()
    return f"{r.temp_min:g} à {r.temp_max:g} °C" if r.temp_min is not None else f"{r.temp_max:g} °C maximum"


def intervalle_texte(r=None):
    r = r or get_reglages()
    return f"{r.intervalle} {'min' if r.unite == 'min' else 's'}"


def config_carte(r=None):
    """Réglages envoyés à la carte. Elle s'en sert aussi pour décider d'un appel sans Internet."""
    r = r or get_reglages()
    return {"interval_s": r.intervalle_secondes, "temp_min": r.temp_min, "temp_max": r.temp_max}


def hors_ligne_apres(r=None):
    """Capteur considéré hors ligne après deux mesures manquées."""
    r = r or get_reglages()
    return 2 * r.intervalle_secondes + 60
