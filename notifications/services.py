"""
Systeme d'alertes SmartSense AI.

- 3 canaux independants : Gmail, Telegram, ntfy (si l'un echoue, les autres partent quand meme).
- Cooldown : pas deux alertes du meme type dans un delai de ALERT_COOLDOWN_MINUTES.
- Chaque alerte et le resultat de chaque canal sont enregistres en base
  (page Smart Alerts).

Les modules IA (anomalie, prediction) appelleront dispatch_alert() avec
leur propre type : TYPE_ANOMALY ou TYPE_PREDICTION.
"""
import unicodedata
from datetime import timedelta

import requests
import telebot
from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone

from .models import Alert, AlertDelivery


def _ascii(text):
    """Les en-tetes HTTP (titre ntfy) n'acceptent pas bien les accents."""
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")


# ---------------------------------------------------------------- canaux

def send_gmail(alert, to=None):
    send_mail(
        subject=alert.title,
        message=alert.message,
        from_email=settings.EMAIL_HOST_USER,
        recipient_list=[to or settings.EMAIL_HOST_USER],
        fail_silently=False,
    )


def send_telegram(alert, chat_id=None):
    bot = telebot.TeleBot(settings.TELEGRAM_TOKEN)
    bot.send_message(chat_id or settings.TELEGRAM_CHAT_ID, f"{alert.title}\n{alert.message}")


def send_ntfy(alert):
    priority = "urgent" if alert.severity == Alert.SEVERITY_CRITICAL else "high"
    r = requests.post(
        f"https://ntfy.sh/{settings.NTFY_TOPIC}",
        data=alert.message.encode("utf-8"),
        headers={
            "Title": _ascii(f"SmartSense AI - {alert.title}"),
            "Priority": priority,
            "Tags": "warning,thermometer",
        },
        timeout=10,
    )
    r.raise_for_status()


CHANNELS = [
    ("gmail", send_gmail, ">>> Mail envoye", ">>> Erreur Gmail :"),
    ("telegram", send_telegram, ">>> Telegram envoye", ">>> Erreur Telegram :"),
    ("ntfy", send_ntfy, ">>> Notification ntfy envoyee", ">>> Erreur ntfy :"),
]


def channel_enabled(channel):
    """Un canal n'est utilise que si ses identifiants sont remplis dans .env."""
    if channel == "gmail":
        return bool(settings.EMAIL_HOST_USER and settings.EMAIL_HOST_PASSWORD)
    if channel == "telegram":
        return bool(settings.TELEGRAM_TOKEN)
    if channel == "ntfy":
        return bool(settings.NTFY_TOPIC)
    return False


# ---------------------------------------------------------------- logique

def cooldown_minutes():
    return int(getattr(settings, "ALERT_COOLDOWN_MINUTES", 10))


def in_cooldown(alert_type):
    """True si une alerte du meme type a deja ete envoyee pendant le cooldown."""
    minutes = cooldown_minutes()
    if minutes <= 0:
        return False
    since = timezone.now() - timedelta(minutes=minutes)
    return Alert.objects.filter(alert_type=alert_type, created_at__gte=since).exists()


def dispatch_alert(alert_type, severity, title, message, measure=None):
    """
    Cree l'alerte et l'envoie sur les 3 canaux.
    Renvoie l'objet Alert, ou None si l'alerte est bloquee par le cooldown.
    """
    if in_cooldown(alert_type):
        print(f">>> Alerte '{alert_type}' ignoree : cooldown de {cooldown_minutes()} min en cours")
        return None

    alert = Alert.objects.create(
        alert_type=alert_type,
        severity=severity,
        title=title,
        message=message,
        temp=getattr(measure, "temp", None),
        hum=getattr(measure, "hum", None),
        measure=measure,
    )

    for channel, sender, ok_msg, err_msg in CHANNELS:
        if not channel_enabled(channel):
            print(f">>> Canal {channel} non configure dans .env : ignore")
            continue
        try:
            sender(alert)
            AlertDelivery.objects.create(alert=alert, channel=channel, status="sent")
            print(ok_msg)
        except Exception as e:  # chaque canal est independant
            AlertDelivery.objects.create(alert=alert, channel=channel, status="failed",
                                         error=str(e)[:500])
            print(err_msg, e)

    return alert


def check_measure(measure):
    """
    Regles appliquees a chaque nouvelle mesure :
      1. depassement du seuil de temperature
      2. regles IA (anomalie Isolation Forest, risque predit par Random Forest),
         actives des que les modeles JSON sont presents dans ai_engine/models_json/
    Chaque type d'alerte a son propre cooldown.
    """
    sent = []
    threshold = float(getattr(settings, "ALERT_TEMP_THRESHOLD", 25.0))
    temp = measure.temp

    if temp is not None and temp > threshold:
        severity = Alert.SEVERITY_CRITICAL if temp >= threshold + 5 else Alert.SEVERITY_WARNING
        hum_txt = f" - humidite {measure.hum} %" if measure.hum is not None else ""
        message = f"Alerte ! Temperature = {temp} C (seuil {threshold:g} C){hum_txt}"
        alert = dispatch_alert(Alert.TYPE_THRESHOLD, severity, "Alerte Temperature", message, measure)
        if alert:
            sent.append(alert)

    try:
        from incidents.services import process_measure
        process_measure(measure)
    except Exception as e:  # la gestion des incidents ne doit jamais bloquer les autres alertes
        print(">>> Erreur incidents :", e)

    try:
        from ai_engine.services import check_ai
        sent.extend(check_ai(measure))
    except Exception as e:  # l'IA ne doit jamais bloquer les alertes de seuil
        print(">>> Erreur regles IA :", e)

    return sent
