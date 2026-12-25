from django.conf import settings
from django.db import models
from django.utils import timezone


class Operator(models.Model):
    """Un opérateur : lié à un compte utilisateur, placé à un niveau d'escalade (1, 2 ou 3)."""

    LEVEL_CHOICES = [(1, "Niveau 1 (prévenu en premier)"), (2, "Niveau 2"), (3, "Niveau 3 (prévenu en dernier)")]

    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True,
                                on_delete=models.CASCADE, related_name="operator")
    level = models.PositiveSmallIntegerField("niveau", choices=LEVEL_CHOICES, default=1)
    name = models.CharField("nom affiché", max_length=60)
    role = models.CharField("rôle", max_length=60, default="Opérateur")
    email = models.EmailField(blank=True, help_text="Vide = adresse Gmail du projet")
    telegram_chat_id = models.CharField(max_length=40, blank=True, help_text="Vide = chat Telegram du projet")
    active = models.BooleanField(default=True, editable=False,
                                 help_text="Suit la case « Actif » du compte utilisateur")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["level", "name"]
        verbose_name = "profil opérateur"
        verbose_name_plural = "profil opérateur"

    def __str__(self):
        return f"{self.name} ({self.role})"


class Incident(models.Model):
    """Période pendant laquelle la température est restée hors des seuils."""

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
    temp_min = models.FloatField(null=True, blank=True)
    seuil_bas = models.FloatField(null=True, blank=True, help_text="Seuil bas au moment de l'ouverture")
    seuil_haut = models.FloatField(null=True, blank=True, help_text="Seuil haut au moment de l'ouverture")
    temp_last = models.FloatField(null=True, blank=True)
    hum_last = models.FloatField(null=True, blank=True)
    acknowledged_by = models.ForeignKey(Operator, null=True, blank=True, on_delete=models.SET_NULL,
                                        related_name="+")
    acknowledged_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-started_at"]

    def __str__(self):
        return f"Incident #{self.id} ({self.get_status_display()})"

    @property
    def duree(self):
        s = int(((self.ended_at or timezone.now()) - self.started_at).total_seconds())
        h, m, s = s // 3600, s % 3600 // 60, s % 60
        return f"{h} h {m:02d} min" if h else (f"{m} min {s:02d} s" if m else f"{s} s")


class IncidentAck(models.Model):
    """Accusé de réception et commentaire d'un opérateur pour un incident."""

    incident = models.ForeignKey(Incident, on_delete=models.CASCADE, related_name="acks")
    # PROTECT : un opérateur cité dans un incident se désactive, il ne se supprime pas (traçabilité).
    operator = models.ForeignKey(Operator, on_delete=models.PROTECT, related_name="acks")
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


class JournalEntry(models.Model):
    """
    Journal : tout ce qui se passe pendant la surveillance, dans l'ordre.
    Les messages entre opérateurs sont aussi des lignes du journal (kind = message).
    Une ligne n'est jamais modifiée ni supprimée par l'application.
    """

    OPENED, MEASURE, NOTIFIED = "ouverture", "mesure", "notification"
    CALL = "appel"
    ACK, COMMENT, MESSAGE, CLOSED = "accuse", "commentaire", "message", "cloture"
    KIND_CHOICES = [
        (OPENED, "Ouverture"), (MEASURE, "Mesure hors seuil"), (NOTIFIED, "Opérateur prévenu"),
        (CALL, "Appel téléphonique"),
        (ACK, "Accusé de réception"), (COMMENT, "Commentaire"), (MESSAGE, "Message"),
        (CLOSED, "Clôture automatique"),
    ]

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    kind = models.CharField(max_length=15, choices=KIND_CHOICES, db_index=True)
    incident = models.ForeignKey(Incident, null=True, blank=True, on_delete=models.CASCADE, related_name="journal")
    operator = models.ForeignKey(Operator, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    author = models.CharField(max_length=60, help_text="Nom au moment des faits (« Système » si automatique)")
    text = models.TextField()

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.created_at:%d/%m %H:%M} {self.author} : {self.text[:40]}"
