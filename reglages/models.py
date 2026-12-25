from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


def default_temp_max():
    return float(settings.ALERT_TEMP_THRESHOLD)


class Reglages(models.Model):
    """Réglages modifiables par l'administrateur dans /admin/ (une seule ligne, id = 1)."""

    UNITE_CHOICES = [("s", "secondes"), ("min", "minutes")]

    temp_min = models.FloatField("seuil bas (°C)", null=True, blank=True, default=2,
                                 help_text="Incident si la température passe en dessous. Vide = pas de seuil bas.")
    temp_max = models.FloatField("seuil haut (°C)", default=default_temp_max,
                                 help_text="Incident si la température passe au-dessus. "
                                           "Frigo de laboratoire : 8 °C. Démonstration à température ambiante : 25 °C.")
    intervalle = models.PositiveIntegerField("intervalle entre deux mesures", default=20,
                                             validators=[MinValueValidator(1), MaxValueValidator(1440)])
    unite = models.CharField("unité", max_length=3, choices=UNITE_CHOICES, default="min",
                             help_text="La carte reçoit le nouvel intervalle par MQTT en quelques secondes.")
    modifie_le = models.DateTimeField("modifié le", auto_now=True)

    class Meta:
        verbose_name = "réglages du capteur"
        verbose_name_plural = "réglages du capteur"

    def __str__(self):
        return "Seuils et intervalle de mesure"

    @property
    def intervalle_secondes(self):
        return self.intervalle * (60 if self.unite == "min" else 1)

    def clean(self):
        if self.temp_min is not None and self.temp_max is not None and self.temp_min >= self.temp_max:
            raise ValidationError({"temp_min": "Le seuil bas doit être inférieur au seuil haut."})
        if self.intervalle and self.intervalle_secondes < 5:
            raise ValidationError({"intervalle": "5 secondes au minimum (limite du capteur DHT11)."})

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)
