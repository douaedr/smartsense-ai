"""
Gestion des incidents, de l'escalade vers les opérateurs et de leurs comptes.

Règles d'escalade :
  - Un incident s'ouvre à la première mesure au-dessus du seuil.
  - Chaque mesure au-dessus du seuil incrémente le compteur d'alertes.
  - Tant que PERSONNE n'a accusé réception :
        alertes 1 .. N2      -> opérateurs de niveau 1 prévenus
        alertes N2+1 .. N3   -> opérateurs de niveau 2 prévenus
        alertes > N3         -> opérateurs de niveau 3 prévenus
    (N2 = INCIDENT_LEVEL2_AFTER, N3 = INCIDENT_LEVEL3_AFTER, par défaut 3 et 6)
  - Dès qu'un opérateur accuse réception, l'escalade s'arrête.
  - L'incident se clôture quand la température repasse sous le seuil -> archives.
"""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from notifications.models import Alert, AlertDelivery
from notifications.services import channel_enabled, send_gmail, send_ntfy, send_telegram

from .models import Incident, IncidentAck, Operator

User = get_user_model()


def _threshold():
    return float(getattr(settings, "ALERT_TEMP_THRESHOLD", 25.0))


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

def get_operator(user):
    """
    Profil opérateur du compte connecté.
    Le super-utilisateur (créé avec createsuperuser) devient automatiquement
    le Responsable, avec le droit de gérer les autres comptes.
    """
    if not user or not user.is_authenticated:
        return None
    op = Operator.objects.filter(user=user).first()
    if op is None and user.is_superuser:
        op = Operator.objects.create(
            user=user, level=3, role="Responsable", is_manager=True,
            name=user.get_full_name() or user.username, email=user.email or "",
        )
    return op


def is_manager(user):
    op = get_operator(user)
    return bool(user and user.is_authenticated and (user.is_superuser or (op and op.is_manager and op.active)))


def create_operator(data):
    """Crée un compte utilisateur + son profil opérateur. Renvoie (operator, erreurs)."""
    errors = {}
    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))
    name = str(data.get("name", "")).strip()
    role = str(data.get("role", "")).strip()
    try:
        level = int(data.get("level", 1))
    except (TypeError, ValueError):
        level = 0

    if not username:
        errors["username"] = "Identifiant obligatoire."
    elif User.objects.filter(username__iexact=username).exists():
        errors["username"] = "Cet identifiant existe déjà."
    if not name:
        errors["name"] = "Nom obligatoire."
    if not role:
        errors["role"] = "Rôle obligatoire."
    if level not in (1, 2, 3):
        errors["level"] = "Niveau 1, 2 ou 3."
    try:
        validate_password(password)
    except ValidationError as e:
        errors["password"] = " ".join(e.messages)
    if errors:
        return None, errors

    with transaction.atomic():
        user = User.objects.create_user(username=username, password=password,
                                        email=str(data.get("email", "")).strip())
        op = Operator.objects.create(
            user=user, name=name, role=role, level=level,
            email=str(data.get("email", "")).strip(),
            telegram_chat_id=str(data.get("telegram_chat_id", "")).strip(),
            is_manager=bool(data.get("is_manager")),
        )
    return op, {}


def update_operator(op, data, acting_user):
    """Modifie un opérateur (rôle, niveau, contacts, actif, gestionnaire, mot de passe)."""
    errors = {}
    me = acting_user.operator if hasattr(acting_user, "operator") else None
    for field in ("name", "role", "email", "telegram_chat_id"):
        if field in data:
            setattr(op, field, str(data[field]).strip())
    if "level" in data:
        try:
            lv = int(data["level"])
            if lv not in (1, 2, 3):
                raise ValueError
            op.level = lv
        except (TypeError, ValueError):
            errors["level"] = "Niveau 1, 2 ou 3."
    if "active" in data:
        if me and me.id == op.id and not data["active"]:
            errors["active"] = "Vous ne pouvez pas désactiver votre propre compte."
        else:
            op.active = bool(data["active"])
    if "is_manager" in data:
        if me and me.id == op.id and not data["is_manager"]:
            errors["is_manager"] = "Vous ne pouvez pas retirer vos propres droits."
        else:
            op.is_manager = bool(data["is_manager"])
    if data.get("password"):
        try:
            validate_password(data["password"], op.user)
        except ValidationError as e:
            errors["password"] = " ".join(e.messages)
    if errors:
        return errors

    op.save()
    if op.user:
        op.user.is_active = op.active
        if data.get("password"):
            op.user.set_password(data["password"])
        op.user.save()
    return {}


def delete_operator(op, acting_user):
    me = acting_user.operator if hasattr(acting_user, "operator") else None
    if me and me.id == op.id:
        return "Vous ne pouvez pas supprimer votre propre compte."
    if op.user:
        op.user.delete()  # supprime aussi le profil (CASCADE)
    else:
        op.delete()
    return None


def serialize_operator(op):
    return {
        "id": op.id, "username": op.user.username if op.user else None,
        "name": op.name, "role": op.role, "level": op.level,
        "email": op.email, "telegram_chat_id": op.telegram_chat_id,
        "is_manager": op.is_manager, "active": op.active,
        "created_at": op.created_at.isoformat() if op.created_at else None,
        "last_login": op.user.last_login.isoformat() if op.user and op.user.last_login else None,
    }


# ------------------------------------------------------------------ incidents

def open_incident():
    return Incident.objects.filter(status=Incident.STATUS_OPEN).order_by("-started_at").first()


def notify_operator(incident, operator):
    """Prévient un opérateur sur Gmail, Telegram et ntfy (chaque canal est indépendant)."""
    severity = Alert.SEVERITY_CRITICAL if operator.level == 3 else Alert.SEVERITY_WARNING
    title = f"Incident #{incident.id} - {operator.name} ({operator.role})"
    message = (f"Incident #{incident.id} en cours depuis {timezone.localtime(incident.started_at):%d/%m/%Y %H:%M}. "
               f"Temperature actuelle {incident.temp_last} C (max {incident.temp_max} C), "
               f"{incident.alert_count} alerte(s). Merci d'accuser reception sur SmartSense AI (page Incidents).")
    alert = Alert.objects.create(alert_type=Alert.TYPE_ESCALATION, severity=severity, title=title,
                                 message=message, temp=incident.temp_last, hum=incident.hum_last)

    channels = [
        ("gmail", lambda: send_gmail(alert, to=operator.email or None)),
        ("telegram", lambda: send_telegram(alert, chat_id=operator.telegram_chat_id or None)),
        ("ntfy", lambda: send_ntfy(alert)),
    ]
    for channel, send in channels:
        if not channel_enabled(channel):
            continue
        try:
            send()
            AlertDelivery.objects.create(alert=alert, channel=channel, status="sent")
            print(f">>> Incident #{incident.id} : {operator.name} prevenu par {channel}")
        except Exception as e:
            AlertDelivery.objects.create(alert=alert, channel=channel, status="failed", error=str(e)[:500])
            print(f">>> Incident #{incident.id} : erreur {channel} pour {operator.name} :", e)

    IncidentAck.objects.filter(incident=incident, operator=operator).update(notified_at=timezone.now())


def process_measure(measure):
    """Appelée à chaque nouvelle mesure (POST /post/)."""
    temp = measure.temp
    if temp is None:
        return None
    th = _threshold()
    inc = open_incident()

    # --- Température normale : clôture de l'incident en cours
    if temp <= th:
        if inc:
            inc.status = Incident.STATUS_CLOSED
            inc.ended_at = timezone.now()
            inc.temp_last, inc.hum_last = temp, measure.hum
            inc.save()
            print(f">>> Incident #{inc.id} cloture (temperature revenue a {temp} C)")
        return inc

    # --- Température au-dessus du seuil
    with transaction.atomic():
        if inc is None:
            inc = Incident.objects.create(temp_start=temp, temp_max=temp)
            for op in Operator.objects.filter(active=True):
                IncidentAck.objects.get_or_create(incident=inc, operator=op)
            print(f">>> Incident #{inc.id} ouvert ({temp} C > {th:g} C)")
        inc.alert_count += 1
        inc.temp_last, inc.hum_last = temp, measure.hum
        inc.temp_max = max(inc.temp_max if inc.temp_max is not None else temp, temp)
        inc.save()

    acknowledged = inc.acks.filter(acknowledged=True).exists()
    target = level_for(inc.alert_count)
    if not acknowledged and target > inc.level:
        for lvl in range(inc.level + 1, target + 1):
            ops = Operator.objects.filter(level=lvl, active=True)
            if not ops.exists():
                print(f">>> Incident #{inc.id} : aucun operateur actif de niveau {lvl}")
            for op in ops:
                IncidentAck.objects.get_or_create(incident=inc, operator=op)
                notify_operator(inc, op)
        inc.level = target
        inc.save(update_fields=["level"])
    return inc


def save_ack(incident, operator, acknowledged, comment):
    """Enregistre l'accusé de réception et le commentaire d'UN opérateur."""
    now = timezone.now()
    ack, _ = IncidentAck.objects.get_or_create(incident=incident, operator=operator)
    if acknowledged and not ack.acknowledged:
        ack.acknowledged_at = now
        if incident.acknowledged_by_id is None:
            incident.acknowledged_by = operator
            incident.acknowledged_at = now
    if not acknowledged:
        ack.acknowledged_at = None
    ack.acknowledged = bool(acknowledged)
    ack.comment = str(comment or "")[:1000]
    ack.save()

    first = incident.acks.filter(acknowledged=True).order_by("acknowledged_at").first()
    incident.acknowledged_by = first.operator if first else None
    incident.acknowledged_at = first.acknowledged_at if first else None
    incident.save()
    return incident


def serialize(incident):
    """Incident -> dict JSON (page Incidents et archives)."""
    acks = list(incident.acks.select_related("operator"))
    ack_ops = {a.operator_id for a in acks}
    rows = [(a.operator, a) for a in acks]
    if incident.status == Incident.STATUS_OPEN:  # opérateurs ajoutés après l'ouverture
        rows += [(op, None) for op in Operator.objects.filter(active=True).exclude(id__in=ack_ops)]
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
        "temp_last": incident.temp_last,
        "hum_last": incident.hum_last,
        "acknowledged_by": str(incident.acknowledged_by) if incident.acknowledged_by else None,
        "acknowledged_at": incident.acknowledged_at.isoformat() if incident.acknowledged_at else None,
        "operators": ops,
    }
