"""
API JSON du dashboard SmartSense AI.

Tout est calcule avec l'ORM Django et la bibliotheque standard Python :
pas de NumPy / pandas (bloques par Windows sur le PC de developpement).
"""
from datetime import timedelta

from django.conf import settings
from django.db.models import Avg, Count, Max, Min
from django.http import JsonResponse
from django.utils import timezone

from DHT.models import Dht11
from reglages.services import (filtre_hors_seuils, get_reglages, hors_ligne_apres, hors_seuils,
                               intervalle_texte, plage_texte)

# Humidite au-dessus de laquelle on signale un avertissement.
HUMIDITY_WARNING = 70.0


def _valid_measures():
    """Mesures exploitables : on ignore les lignes ou temp ou hum est vide."""
    return Dht11.objects.exclude(temp__isnull=True).exclude(hum__isnull=True)


def _round(value, digits=1):
    return round(value, digits) if value is not None else None


def _environment_status(latest, reglages, now):
    """Etat global de l'environnement, affiche sur le dashboard."""
    if latest is None:
        return {"code": "no_data", "label": "Aucune donnée",
                "detail": "Aucune mesure n'a encore été reçue."}

    age = (now - latest.dt).total_seconds() if latest.dt else None
    threshold = reglages.temp_max
    if age is not None and age > hors_ligne_apres(reglages):
        return {"code": "offline", "label": "Capteur hors ligne",
                "detail": f"Deux mesures manquées (une mesure attendue toutes les {intervalle_texte(reglages)})."}

    if hors_seuils(latest.temp, reglages):
        return {"code": "critical", "label": "Critique",
                "detail": f"Température hors de la plage autorisée ({plage_texte(reglages)})."}
    if latest.temp > threshold - 2:
        return {"code": "warning", "label": "Vigilance",
                "detail": f"Température proche du seuil de {threshold:g} C."}
    if latest.hum > HUMIDITY_WARNING:
        return {"code": "warning", "label": "Vigilance",
                "detail": f"Humidité élevée (> {HUMIDITY_WARNING:g} %)."}
    return {"code": "normal", "label": "Normal",
            "detail": "Température et humidité dans les valeurs attendues."}


def stats(request):
    """
    GET /api/stats/?limit=60

    Renvoie la derniere mesure, les statistiques (24 h, ou tout l'historique
    s'il n'y a rien sur 24 h), l'etat de l'environnement et la serie des
    `limit` dernieres mesures pour les graphiques.
    """
    try:
        limit = int(request.GET.get("limit", 60))
    except (TypeError, ValueError):
        limit = 60
    limit = max(10, min(limit, 1000))

    reglages = get_reglages()
    threshold = reglages.temp_max
    now = timezone.now()
    qs = _valid_measures()

    latest = qs.order_by("-dt", "-id").first()

    # Statistiques sur 24 h ; si rien sur 24 h, on prend tout l'historique.
    period = "24h"
    period_qs = qs.filter(dt__gte=now - timedelta(hours=24))
    if not period_qs.exists():
        period = "all"
        period_qs = qs

    agg = period_qs.aggregate(
        temp_max=Max("temp"),
        temp_min=Min("temp"),
        temp_avg=Avg("temp"),
        hum_avg=Avg("hum"),
        hum_max=Max("hum"),
        hum_min=Min("hum"),
        count=Count("id"),
    )

    above = period_qs.filter(filtre_hors_seuils(reglages)).count()

    series = list(
        qs.order_by("-dt", "-id").values("id", "temp", "hum", "dt")[:limit]
    )
    series.reverse()  # ordre chronologique pour les graphiques

    def serialize(m):
        return {
            "id": m["id"],
            "temp": _round(m["temp"]),
            "hum": _round(m["hum"]),
            "dt": m["dt"].isoformat() if m["dt"] else None,
        }

    data = {
        "server_time": now.isoformat(),
        "threshold": threshold,
        "threshold_min": reglages.temp_min,
        "interval_text": intervalle_texte(reglages),
        "total_measures": qs.count(),
        "latest": None if latest is None else {
            "id": latest.id,
            "temp": _round(latest.temp),
            "hum": _round(latest.hum),
            "dt": latest.dt.isoformat() if latest.dt else None,
            "age_seconds": int((now - latest.dt).total_seconds()) if latest.dt else None,
        },
        "status": _environment_status(latest, reglages, now),
        "period": period,
        "stats": {
            "temp_max": _round(agg["temp_max"]),
            "temp_min": _round(agg["temp_min"]),
            "temp_avg": _round(agg["temp_avg"]),
            "hum_avg": _round(agg["hum_avg"]),
            "hum_max": _round(agg["hum_max"]),
            "hum_min": _round(agg["hum_min"]),
            "count": agg["count"],
            "above_threshold": above,
        },
        "series": [serialize(m) for m in series],
    }
    return JsonResponse(data)


def alerts(request):
    """
    GET /api/alerts/?limit=50

    Historique des alertes avec le statut d'envoi de chaque canal,
    plus quelques indicateurs pour la page Smart Alerts.
    """
    from notifications.models import Alert, AlertDelivery

    try:
        limit = int(request.GET.get("limit", 50))
    except (TypeError, ValueError):
        limit = 50
    limit = max(1, min(limit, 500))

    now = timezone.now()
    alerts_qs = Alert.objects.prefetch_related("deliveries").order_by("-created_at")[:limit]

    deliveries_total = AlertDelivery.objects.count()
    deliveries_sent = AlertDelivery.objects.filter(status="sent").count()

    items = []
    for a in alerts_qs:
        items.append({
            "id": a.id,
            "created_at": a.created_at.isoformat(),
            "type": a.alert_type,
            "type_label": a.get_alert_type_display(),
            "severity": a.severity,
            "severity_label": a.get_severity_display(),
            "title": a.title,
            "message": a.message,
            "temp": _round(a.temp),
            "hum": _round(a.hum),
            "deliveries": [
                {"channel": d.channel, "label": d.get_channel_display(),
                 "status": d.status, "error": d.error}
                for d in a.deliveries.all()
            ],
        })

    data = {
        "server_time": now.isoformat(),
        "range": plage_texte(),
        "cooldown_minutes": int(getattr(settings, "ALERT_COOLDOWN_MINUTES", 10)),
        "summary": {
            "total": Alert.objects.count(),
            "last_24h": Alert.objects.filter(created_at__gte=now - timedelta(hours=24)).count(),
            "critical": Alert.objects.filter(severity=Alert.SEVERITY_CRITICAL).count(),
            "delivery_rate": round(100 * deliveries_sent / deliveries_total, 1) if deliveries_total else None,
        },
        "alerts": items,
    }
    return JsonResponse(data)


# ====================================================================
#  History & Statistics
# ====================================================================
from datetime import datetime, time as dtime

from django.db.models.functions import TruncDay, TruncMonth, TruncWeek
from django.utils.dateparse import parse_date


def _between(qs, field, request):
    """Filtre ?from=AAAA-MM-JJ&to=AAAA-MM-JJ (dates incluses). Renvoie (queryset, date_from, date_to)."""
    def lire(nom):
        try:
            return parse_date(request.GET.get(nom) or "")
        except ValueError:  # date impossible, par exemple 2026-02-31
            return None
    d_from, d_to = lire("from"), lire("to")
    tz = timezone.get_current_timezone()
    if d_from:
        qs = qs.filter(**{field + "__gte": timezone.make_aware(datetime.combine(d_from, dtime.min), tz)})
    if d_to:
        fin = timezone.make_aware(datetime.combine(d_to + timedelta(days=1), dtime.min), tz)
        qs = qs.filter(**{field + "__lt": fin})
    return qs, d_from, d_to


def filtered_measures(request):
    """Mesures valides de la période demandée."""
    return _between(_valid_measures(), "dt", request)


def _range_summary(qs):
    agg = qs.aggregate(
        count=Count("id"),
        temp_min=Min("temp"), temp_max=Max("temp"), temp_avg=Avg("temp"),
        hum_min=Min("hum"), hum_max=Max("hum"), hum_avg=Avg("hum"),
    )
    return {k: (_round(v) if k != "count" else v) for k, v in agg.items()}


def history(request):
    """
    GET /api/history/?from=&to=&page=1&page_size=50
    Mesures paginees (plus recentes d'abord) + resume statistique de la periode.
    """
    qs, d_from, d_to = filtered_measures(request)

    try:
        page = max(1, int(request.GET.get("page", 1)))
    except (TypeError, ValueError):
        page = 1
    try:
        page_size = max(10, min(int(request.GET.get("page_size", 50)), 200))
    except (TypeError, ValueError):
        page_size = 50

    total = qs.count()
    pages = max(1, (total + page_size - 1) // page_size)
    page = min(page, pages)
    start = (page - 1) * page_size

    rows = qs.order_by("-dt", "-id").values("id", "temp", "hum", "dt")[start:start + page_size]
    threshold = get_reglages().temp_max

    return JsonResponse({
        "from": d_from.isoformat() if d_from else None,
        "to": d_to.isoformat() if d_to else None,
        "threshold": threshold,
        "threshold_min": get_reglages().temp_min,
        "page": page,
        "pages": pages,
        "page_size": page_size,
        "total": total,
        "summary": _range_summary(qs),
        "above_threshold": qs.filter(filtre_hors_seuils()).count(),
        "items": [
            {"id": r["id"], "temp": _round(r["temp"]), "hum": _round(r["hum"]),
             "dt": r["dt"].isoformat() if r["dt"] else None}
            for r in rows
        ],
    })


TRUNC = {"day": TruncDay, "week": TruncWeek, "month": TruncMonth}


def history_aggregate(request):
    """
    GET /api/history/aggregate/?period=day|week|month&from=&to=
    Statistiques par jour, semaine ou mois.
    """
    period = request.GET.get("period", "day")
    if period not in TRUNC:
        period = "day"
    qs, _, _ = filtered_measures(request)

    rows = (
        qs.annotate(p=TRUNC[period]("dt"))
          .values("p")
          .annotate(count=Count("id"),
                    temp_min=Min("temp"), temp_max=Max("temp"), temp_avg=Avg("temp"),
                    hum_min=Min("hum"), hum_max=Max("hum"), hum_avg=Avg("hum"))
          .order_by("p")
    )
    return JsonResponse({
        "period": period,
        "rows": [
            {"period_start": r["p"].isoformat() if r["p"] else None,
             "count": r["count"],
             "temp_min": _round(r["temp_min"]), "temp_max": _round(r["temp_max"]),
             "temp_avg": _round(r["temp_avg"]),
             "hum_min": _round(r["hum_min"]), "hum_max": _round(r["hum_max"]),
             "hum_avg": _round(r["hum_avg"])}
            for r in rows
        ],
    })


# ====================================================================
#  AI Assistant
# ====================================================================
import json

from django.views.decorators.http import require_POST


@require_POST
def assistant_api(request):
    """
    POST /api/assistant/   corps JSON : {"question": "..."}
    Reponse : {"intent": "...", "answer": "..."} construite a partir de la base.
    """
    try:
        payload = json.loads(request.body or b"{}")
    except ValueError:
        return JsonResponse({"error": "JSON invalide"}, status=400)

    question = str(payload.get("question", "")).strip()[:500]
    if not question:
        return JsonResponse({"error": "Question vide"}, status=400)

    from ai_engine.assistant import answer
    try:
        return JsonResponse(answer(question))
    except Exception as e:
        print(">>> Erreur assistant :", e)
        return JsonResponse({"intent": "error",
                             "answer": "Une erreur est survenue pendant l'analyse des données."}, status=500)


# ====================================================================
#  AI Analytics
# ====================================================================

def analytics(request):
    """
    GET /api/analytics/?limit=200
    Resultats des modeles IA sur les dernieres mesures : anomalies, predictions,
    score de risque, tendance et recommandations.
    """
    from ai_engine import services as ai
    from ai_engine.assistant import _slope_per_hour, _window_points, stability_text

    try:
        limit = int(request.GET.get("limit", 200))
    except (TypeError, ValueError):
        limit = 200
    limit = max(30, min(limit, 1000))

    threshold = get_reglages().temp_max
    status = ai.models_status()
    series = ai.analyze_series(limit)

    data = {"threshold": threshold, "models": status, "has_data": bool(series)}
    if not series:
        return JsonResponse(data)

    last = series[-1]
    pts, label = _window_points()
    slope = _slope_per_hour(pts) if len(pts) >= 3 else None
    score, level = ai.risk_score(last["temp"], last["pred"], last["is_anomaly"], threshold)

    def ser(r):
        return {
            "dt": r["dt"].isoformat(),
            "temp": _round(r["temp"]), "hum": _round(r["hum"]),
            "anomaly_score": None if r["anomaly_score"] is None else round(r["anomaly_score"], 4),
            "is_anomaly": r["is_anomaly"],
            "pred": _round(r["pred"]),
            "pred_dt": r["pred_dt"].isoformat() if r["pred_dt"] else None,
            "methode": r["methode"],
        }

    anomalies = [r for r in series if r["is_anomaly"]]
    data.update({
        "latest": ser(last),
        "latest_pred_out": last["pred"] is not None and hors_seuils(last["pred"]),
        "models_used": last["methode"] != "Tendance",
        "risk": {"score": score, "level": level},
        "trend": {"slope_per_hour": None if slope is None else round(slope, 3),
                  "text": stability_text(pts, label) if len(pts) >= 3 else None},
        "recommendations": ai.recommendations(last, threshold, slope),
        "anomalies_count": len(anomalies),
        "anomalies": [ser(r) for r in anomalies[-10:][::-1]],
        "series": [ser(r) for r in series],
    })
    return JsonResponse(data)


# ====================================================================
#  Incidents et opérateurs
# ====================================================================

def _json_body(request):
    try:
        return json.loads(request.body or b"{}"), None
    except ValueError:
        return None, JsonResponse({"error": "JSON invalide"}, status=400)


def incidents_current(request):
    """GET /api/incidents/current/ : incident en cours (ou null), opérateur connecté, configuration."""
    from incidents import services as inc_svc
    from incidents.models import Incident

    me = inc_svc.get_operator(request.user)
    n2, n3 = inc_svc.level_limits()
    current = inc_svc.open_incident()
    counts = {lv: inc_svc.active_operators().filter(level=lv).count() for lv in (1, 2, 3)}
    return JsonResponse({
        "threshold": get_reglages().temp_max,
        "levels": {"n2": n2, "n3": n3, "operators_per_level": counts},
        "me": inc_svc.serialize_operator(me) if me else None,
        "stats": {"total": Incident.objects.count(),
                  "closed": Incident.objects.filter(status=Incident.STATUS_CLOSED).count()},
        "incident": inc_svc.serialize(current) if current else None,
    })


def incidents_archive(request):
    """GET /api/incidents/archive/?limit=50 : incidents clôturés (archives)."""
    from incidents import services as inc_svc
    from incidents.models import Incident

    try:
        limit = max(1, min(int(request.GET.get("limit", 50)), 500))
    except (TypeError, ValueError):
        limit = 50
    qs = Incident.objects.filter(status=Incident.STATUS_CLOSED).order_by("-started_at")[:limit]
    return JsonResponse({"incidents": [inc_svc.serialize(i) for i in qs]})


@require_POST
def incident_ack(request, incident_id):
    """POST /api/incidents/<id>/ack/  {"acknowledged": true, "comment": "..."} — l'opérateur connecté uniquement."""
    from incidents import services as inc_svc
    from incidents.models import Incident

    me = inc_svc.get_operator(request.user)
    if me is None or not me.active:
        return JsonResponse({"error": "Votre compte n'est pas un opérateur actif."}, status=403)
    try:
        incident = Incident.objects.get(id=incident_id)
    except Incident.DoesNotExist:
        return JsonResponse({"error": "Incident introuvable"}, status=404)
    if incident.status != Incident.STATUS_OPEN:
        return JsonResponse({"error": "Cet incident est déjà clôturé."}, status=400)
    data, err = _json_body(request)
    if err:
        return err
    error = inc_svc.save_ack(incident, me, data.get("acknowledged"), data.get("comment"))
    if error:
        return JsonResponse({"error": error}, status=400)
    incident.refresh_from_db()
    return JsonResponse({"ok": True, "incident": inc_svc.serialize(incident)})


# ====================================================================
#  Journal et messages entre opérateurs
# ====================================================================

def filtered_journal(request):
    """Lignes du journal filtrées par ?kind=&from=&to= (dates incluses), ordre chronologique."""
    from incidents.models import JournalEntry

    qs = JournalEntry.objects.all()
    kind = request.GET.get("kind")
    if kind in dict(JournalEntry.KIND_CHOICES):
        qs = qs.filter(kind=kind)
    return _between(qs, "created_at", request)


def journal_api(request):
    """GET /api/journal/?kind=&from=&to=&limit=200 : lignes les plus récentes d'abord."""
    from incidents.services import serialize_entry

    try:
        limit = max(1, min(int(request.GET.get("limit", 200)), 1000))
    except (TypeError, ValueError):
        limit = 200
    qs, _, _ = filtered_journal(request)
    return JsonResponse({"total": qs.count(),
                         "entries": [serialize_entry(e) for e in qs.order_by("-id")[:limit]]})


def messages_api(request):
    """
    GET  /api/messages/  : 50 derniers messages, du plus ancien au plus récent
    POST /api/messages/  {"text": "..."} : message de l'opérateur connecté
    """
    from incidents import services as inc_svc
    from incidents.models import JournalEntry

    if request.method == "POST":
        me = inc_svc.get_operator(request.user)
        if me is None or not me.active:
            return JsonResponse({"error": "Votre compte n'est pas un opérateur actif."}, status=403)
        data, err = _json_body(request)
        if err:
            return err
        text = str(data.get("text") or "").strip()[:500]
        if not text:
            return JsonResponse({"error": "Message vide."}, status=400)
        return JsonResponse({"message": inc_svc.serialize_entry(inc_svc.post_message(me, text))}, status=201)

    last = JournalEntry.objects.filter(kind=JournalEntry.MESSAGE).order_by("-id")[:50]
    return JsonResponse({"messages": [inc_svc.serialize_entry(e) for e in reversed(last)]})


# ====================================================================
#  Notifications du navigateur (Web Push)
# ====================================================================

def push_api(request):
    """
    GET  /api/push/ : clé publique du serveur
    POST /api/push/ : {"subscription": {...}} active, {"unsubscribe": "<endpoint>"} désactive
    """
    from notifications.models import PushSubscription
    from notifications.webpush import endpoint_ok, public_key

    if request.method != "POST":
        return JsonResponse({"public_key": public_key()})
    data, err = _json_body(request)
    if err:
        return err
    if data.get("unsubscribe"):
        PushSubscription.objects.filter(user=request.user, endpoint=data["unsubscribe"]).delete()
        return JsonResponse({"ok": True})
    sub = data.get("subscription") or {}
    keys = sub.get("keys") or {}
    endpoint, p256dh, auth = str(sub.get("endpoint", "")), str(keys.get("p256dh", "")), str(keys.get("auth", ""))
    if not endpoint_ok(endpoint) or len(endpoint) > 1000 or not (0 < len(p256dh) <= 200 and 0 < len(auth) <= 100):
        return JsonResponse({"error": "Abonnement invalide."}, status=400)
    PushSubscription.objects.update_or_create(
        endpoint=endpoint, defaults={"user": request.user, "p256dh": p256dh, "auth": auth})
    return JsonResponse({"ok": True}, status=201)
