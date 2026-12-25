from django.conf import settings
from django.db import models


class Alert(models.Model):
    """Une alerte declenchee par le systeme (seuil, anomalie IA ou prediction)."""

    TYPE_THRESHOLD = "threshold"
    TYPE_ANOMALY = "anomaly"
    TYPE_PREDICTION = "prediction"
    TYPE_ESCALATION = "escalation"
    TYPE_CHOICES = [
        (TYPE_THRESHOLD, "Seuil dépassé"),
        (TYPE_ANOMALY, "Anomalie IA"),
        (TYPE_PREDICTION, "Alerte préventive"),
        (TYPE_ESCALATION, "Escalade opérateur"),
    ]

    SEVERITY_INFO = "info"
    SEVERITY_WARNING = "warning"
    SEVERITY_CRITICAL = "critical"
    SEVERITY_CHOICES = [
        (SEVERITY_INFO, "Info"),
        (SEVERITY_WARNING, "Avertissement"),
        (SEVERITY_CRITICAL, "Critique"),
    ]

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    alert_type = models.CharField(max_length=20, choices=TYPE_CHOICES, db_index=True)
    severity = models.CharField(max_length=10, choices=SEVERITY_CHOICES)
    title = models.CharField(max_length=120)
    message = models.TextField()
    temp = models.FloatField(null=True, blank=True)
    hum = models.FloatField(null=True, blank=True)
    measure = models.ForeignKey(
        "DHT.Dht11", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="alerts",
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"[{self.get_severity_display()}] {self.title} ({self.created_at:%d/%m %H:%M})"


class AlertDelivery(models.Model):
    """Resultat de l'envoi d'une alerte sur un canal (Gmail, Telegram, ntfy)."""

    CHANNEL_CHOICES = [
        ("gmail", "Gmail"),
        ("telegram", "Telegram"),
        ("ntfy", "ntfy"),
        ("webpush", "Navigateur"),
    ]
    STATUS_CHOICES = [
        ("sent", "Envoyé"),
        ("failed", "Échec"),
    ]

    alert = models.ForeignKey(Alert, on_delete=models.CASCADE, related_name="deliveries")
    channel = models.CharField(max_length=20, choices=CHANNEL_CHOICES)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES)
    error = models.TextField(blank=True, default="")
    sent_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["channel"]

    def __str__(self):
        return f"{self.get_channel_display()} : {self.get_status_display()}"


class PushSubscription(models.Model):
    """Un navigateur (PC ou téléphone) sur lequel un opérateur a activé les notifications."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="push_subscriptions")
    endpoint = models.URLField(max_length=1000, unique=True)
    p256dh = models.CharField(max_length=200)
    auth = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user} · {self.endpoint[:40]}"
