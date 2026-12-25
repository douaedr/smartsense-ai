"""
Gestion des incidents, de l'escalade vers les opérateurs et du journal.
(Les comptes sont gérés par l'administrateur dans /admin/.)

Règles d'escalade :
  - Un incident s'ouvre à la première mesure hors des seuils (trop chaud ou trop froid).
  - Chaque mesure hors seuil incrémente le compteur d'alertes.
  - Tant que PERSONNE n'a accusé réception :
        alertes 1 .. N2      -> opérateurs de niveau 1 prévenus
        alertes N2+1 .. N3   -> opérateurs de niveau 2 prévenus
        alertes > N3         -> opérateurs de niveau 3 prévenus
    (N2 = INCIDENT_LEVEL2_AFTER, N3 = INCIDENT_LEVEL3_AFTER, par défaut 3 et 6)
  - Dès qu'un opérateur accuse réception, l'escalade s'arrête. Les autres peuvent encore accuser.
  - Un opérateur accuse une seule fois et valide un seul commentaire : ensuite, c'est figé.
  - Personne ne clôture : l'incident se ferme tout seul quand la température redevient normale.
"""
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from notifications.models import Alert, AlertDelivery
from notifications.services import channel_enabled, clean_error, send_gmail, send_ntfy, send_telegram
from notifications.webpush import send_webpush
from reglages.services import get_reglages, hors_seuils, plage_texte

from .models import Incident, IncidentAck, JournalEntry, Operator


def log(kind, text, incident=None, operator=None):
    """Ajoute une ligne au journal."""
    return JournalEntry.objects.create(kind=kind, text=text, incident=incident, operator=operator,
                                       author=operator.name if operator else "Système")


def level_limits():
    return (int(getattr(settings, "INCIDENT_LEVEL2_AFTER", 3)),
            int(getattr(settings, "INCIDENT_LEVEL3_AFTER", 6)))


def level_for(count):
    n2, n3 = level_limits()
    if count <= n2:
        return 1
    if count <= n3:
        return 2
    return 3


# ------------------------------------------------------------------ comptes

def active_operators():
    """Opérateurs à prévenir. L'administrateur ne fait pas partie de l'escalade."""
    return Operator.objects.filter(active=True).exclude(user__is_staff=True)


def get_operator(user):
    """Profil opérateur du compte connecté (None pour un compte de simple consultation)."""
    if not user or not user.is_authenticated:
        return None
    return Operator.objects.filter(user=user).first()


def serialize_operator(op):
    return {"id": op.id, "name": op.name, "role": op.role, "level": op.level, "active": op.active}


# ------------------------------------------------------------------ incidents

def open_incident():
    return Incident.objects.filter(status=Incident.STATUS_OPEN).order_by("-started_at").first()


def notify_operator(incident, operator):
    """Prévient un opérateur sur chaque canal configuré (les canaux sont indépendants)."""
    severity = Alert.SEVERITY_CRITICAL if operator.level == 3 else Alert.SEVERITY_WARNING
    title = f"Incident #{incident.id} - {operator.name} ({operator.role})"
    message = (f"Incident #{incident.id} en cours depuis {timezone.localtime(incident.started_at):%d/%m/%Y %H:%M}. "
               f"Temperature actuelle {incident.temp_last} C (min {incident.temp_min} C, max {incident.temp_max} C), "
               f"{incident.alert_count} alerte(s). Merci d'accuser reception sur SmartSense AI (Dashboard).")
    alert = Alert.objects.create(alert_type=Alert.TYPE_ESCALATION, severity=severity, title=title,
                                 message=message, temp=incident.temp_last, hum=incident.hum_last)

    channels = [
        ("gmail", lambda: send_gmail(alert, to=operator.email or None)),
        ("telegram", lambda: send_telegram(alert, chat_id=operator.telegram_chat_id or None)),
        ("ntfy", lambda: send_ntfy(alert)),
        ("webpush", lambda: send_webpush(alert, users=[operator.user_id])),
    ]
    resultats = []
    for channel, send in channels:
        if not channel_enabled(channel, operator.user_id):
            continue
        try:
            send()
            AlertDelivery.objects.create(alert=alert, channel=channel, status="sent")
            resultats.append(f"{channel} envoyé")
            print(f">>> Incident #{incident.id} : {operator.name} prevenu par {channel}")
        except Exception as e:
            AlertDelivery.objects.create(alert=alert, channel=channel, status="failed", error=clean_error(e))
            resultats.append(f"{channel} en échec")
            print(f">>> Incident #{incident.id} : erreur {channel} pour {operator.name} :", clean_error(e))

    IncidentAck.objects.filter(incident=incident, operator=operator).update(notified_at=timezone.now())
    log(JournalEntry.NOTIFIED, f"{operator.name} (niveau {operator.level}) prévenu : "
        + (", ".join(resultats) or "aucun canal configuré, visible sur le dashboard"), incident)


def process_measure(measure):
    """Appelée à chaque nouvelle mesure (MQTT ou POST /post/)."""
    temp = measure.temp
    if temp is None:
        return None
    reglages = get_reglages()
    inc = open_incident()

    # --- Température normale : clôture automatique de l'incident en cours
    if not hors_seuils(temp, reglages):
        if inc:
            with transaction.atomic():
                inc.status = Incident.STATUS_CLOSED
                inc.ended_at = timezone.now()
                inc.temp_last, inc.hum_last = temp, measure.hum
                inc.save(update_fields=["status", "ended_at", "temp_last", "hum_last"])
                log(JournalEntry.CLOSED, f"Retour à la normale : {temp} °C (plage {plage_texte(reglages)})", inc)
            print(f">>> Incident #{inc.id} cloture (temperature revenue a {temp} C)")
        return inc

    # --- Température hors des seuils
    with transaction.atomic():
        if inc is None:
            inc = Incident.objects.create(temp_start=temp, temp_max=temp, temp_min=temp,
                                          seuil_bas=reglages.temp_min, seuil_haut=reglages.temp_max)
            for op in active_operators():
                IncidentAck.objects.get_or_create(incident=inc, operator=op)
            log(JournalEntry.OPENED, f"Incident #{inc.id} : {temp} °C, hors de la plage {plage_texte(reglages)}", inc)
            print(f">>> Incident #{inc.id} ouvert ({temp} C, plage {plage_texte(reglages)})")
        else:
            log(JournalEntry.MEASURE, f"Température toujours hors seuil : {temp} °C", inc)
        inc.alert_count += 1
        inc.temp_last, inc.hum_last = temp, measure.hum
        inc.temp_max = temp if inc.temp_max is None else max(inc.temp_max, temp)
        inc.temp_min = temp if inc.temp_min is None else min(inc.temp_min, temp)
        inc.save(update_fields=["alert_count", "temp_last", "hum_last", "temp_max", "temp_min"])

    acknowledged = inc.acks.filter(acknowledged=True).exists()
    target = level_for(inc.alert_count)
    if not acknowledged and target > inc.level:
        for lvl in range(inc.level + 1, target + 1):
            ops = active_operators().filter(level=lvl)
            if not ops.exists():
                log(JournalEntry.NOTIFIED, f"Aucun opérateur actif au niveau {lvl}", inc)
            for op in ops:
                IncidentAck.objects.get_or_create(incident=inc, operator=op)
                notify_operator(inc, op)
        inc.level = target
        inc.save(update_fields=["level"])
    return inc


@transaction.atomic
def save_ack(incident, operator, acknowledged, comment):
    """
    Accusé de réception et commentaire d'UN opérateur. Renvoie un message d'erreur ou None.
    L'accusé se fait une seule fois ; le commentaire est figé une fois validé.
    """
    now = timezone.now()
    comment = str(comment or "").strip()[:1000]
    ack, _ = IncidentAck.objects.get_or_create(incident=incident, operator=operator)

    if not ack.acknowledged and not acknowledged:
        return "Cochez d'abord l'accusé de réception."
    if ack.comment and comment and comment != ack.comment:
        return "Votre commentaire est déjà validé. Utilisez les messages pour ajouter une information."

    if not ack.acknowledged:
        ack.acknowledged, ack.acknowledged_at = True, now
        log(JournalEntry.ACK, "a vu l'alerte et accuse réception", incident, operator)
        if incident.acknowledged_by_id is None:
            incident.acknowledged_by, incident.acknowledged_at = operator, now
            incident.save(update_fields=["acknowledged_by", "acknowledged_at"])
    if comment and not ack.comment:
        ack.comment = comment
        log(JournalEntry.COMMENT, comment, incident, operator)
    ack.save(update_fields=["acknowledged", "acknowledged_at", "comment", "updated_at"])
    return None


def log_appel(temp):
    """La carte a demandé un appel à l'ancien Android (elle ne sait pas si quelqu'un a décroché)."""
    return log(JournalEntry.CALL, f"Appel téléphonique demandé par la carte ({temp:g} °C)", open_incident())


def post_message(operator, text):
    """Message d'un opérateur aux autres, rattaché à l'incident en cours s'il y en a un."""
    return log(JournalEntry.MESSAGE, text, open_incident(), operator)


def serialize_entry(e):
    return {"id": e.id, "created_at": e.created_at.isoformat(),
            "time": f"{timezone.localtime(e.created_at):%Hh%M}",
            "kind": e.kind, "kind_label": e.get_kind_display(),
            "incident": e.incident_id, "author": e.author, "text": e.text}


def serialize(incident):
    """Incident -> dict JSON (page Incidents et archives)."""
    acks = list(incident.acks.select_related("operator"))
    ack_ops = {a.operator_id for a in acks}
    rows = [(a.operator, a) for a in acks]
    if incident.status == Incident.STATUS_OPEN:  # opérateurs ajoutés après l'ouverture
        rows += [(op, None) for op in active_operators().exclude(id__in=ack_ops)]
    rows.sort(key=lambda r: (r[0].level, r[0].name))

    ops = [{
        "id": op.id, "level": op.level, "name": op.name, "role": op.role, "active": op.active,
        "notified_at": a.notified_at.isoformat() if a and a.notified_at else None,
        "acknowledged": bool(a and a.acknowledged),
        "acknowledged_at": a.acknowledged_at.isoformat() if a and a.acknowledged_at else None,
        "comment": a.comment if a else "",
    } for op, a in rows]

    end = incident.ended_at or timezone.now()
    return {
        "id": incident.id,
        "status": incident.status,
        "status_label": incident.get_status_display(),
        "started_at": incident.started_at.isoformat(),
        "ended_at": incident.ended_at.isoformat() if incident.ended_at else None,
        "duration_seconds": int((end - incident.started_at).total_seconds()),
        "alert_count": incident.alert_count,
        "level": incident.level,
        "temp_start": incident.temp_start,
        "temp_max": incident.temp_max,
        "temp_min": incident.temp_min,
        "temp_last": incident.temp_last,
        "hum_last": incident.hum_last,
        "acknowledged_by": str(incident.acknowledged_by) if incident.acknowledged_by else None,
        "acknowledged_at": incident.acknowledged_at.isoformat() if incident.acknowledged_at else None,
        "operators": ops,
    }
