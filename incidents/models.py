from django.conf import settings
from django.db import models


class Operator(models.Model):
    """Un opérateur : lié à un compte utilisateur, placé à un niveau d'escalade (1, 2 ou 3)."""

    LEVEL_CHOICES = [(1, "Niveau 1 (prévenu en premier)"), (2, "Niveau 2"), (3, "Niveau 3 (prévenu en dernier)")]

    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True,
                                on_delete=models.CASCADE, related_name="operator")
    level = models.PositiveSmallIntegerField(choices=LEVEL_CHOICES, default=1)
    name = models.CharField(max_length=60)
    role = models.CharField(max_length=60)
    email = models.EmailField(blank=True, help_text="Vide = adresse Gmail du projet")
    telegram_chat_id = models.CharField(max_length=40, blank=True, help_text="Vide = chat Telegram du projet")
    is_manager = models.BooleanField(default=False, help_text="Peut créer et gérer les comptes des opérateurs")
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["level", "name"]

    def __str__(self):
        return f"{self.name} ({self.role})"


class Incident(models.Model):
    """Période pendant laquelle la température est restée au-dessus du seuil."""

    STATUS_OPEN = "open"
    STATUS_CLOSED = "closed"
    STATUS_CHOICES = [(STATUS_OPEN, "En cours"), (STATUS_CLOSED, "Clôturé")]

    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=STATUS_OPEN, db_index=True)
    started_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    alert_count = models.PositiveIntegerField(default=0)
    level = models.PositiveSmallIntegerField(default=0, help_text="Dernier niveau d'escalade atteint")
    temp_start = models.FloatField(null=True, blank=True)
    temp_max = models.FloatField(null=True, blank=True)
    temp_last = models.FloatField(null=True, blank=True)
    hum_last = models.FloatField(null=True, blank=True)
    acknowledged_by = models.ForeignKey(Operator, null=True, blank=True, on_delete=models.SET_NULL,
                                        related_name="+")
    acknowledged_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-started_at"]

    def __str__(self):
        return f"Incident #{self.id} ({self.get_status_display()})"


class IncidentAck(models.Model):
    """Accusé de réception et commentaire d'un opérateur pour un incident."""

    incident = models.ForeignKey(Incident, on_delete=models.CASCADE, related_name="acks")
    operator = models.ForeignKey(Operator, on_delete=models.CASCADE, related_name="acks")
    notified_at = models.DateTimeField(null=True, blank=True)
    acknowledged = models.BooleanField(default=False)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    comment = models.TextField(blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["operator__level", "operator__name"]
        constraints = [models.UniqueConstraint(fields=["incident", "operator"], name="unique_ack_per_operator")]

    def __str__(self):
        return f"#{self.incident_id} · {self.operator.name}"
