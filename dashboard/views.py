import csv

from django.conf import settings
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.templatetags.static import static
from django.utils import timezone

from reglages.services import filtre_hors_seuils, get_reglages, intervalle_texte, plage_texte

from . import api


def _ctx(request, page, title, **extra):
    """Contexte commun : page active, titre, réglages, opérateur connecté."""
    from incidents.services import get_operator
    reglages = get_reglages()
    ctx = {
        "page": page,
        "title": title,
        "threshold": reglages.temp_max,
        "threshold_min": reglages.temp_min,
        "plage": plage_texte(reglages),
        "intervalle": intervalle_texte(reglages),
        "me": get_operator(request.user),
    }
    ctx.update(extra)
    return ctx


def dashboard_home(request):
    return render(request, "dashboard/dashboard.html", _ctx(request, "dashboard", "Dashboard"))


def analytics(request):
    return render(request, "dashboard/analytics.html", _ctx(request, "analytics", "AI Analytics"))


def alerts(request):
    return render(request, "dashboard/alerts.html",
                  _ctx(request, "alerts", "Smart Alerts",
                       cooldown=getattr(settings, "ALERT_COOLDOWN_MINUTES", 10)))


def incidents(request):
    return render(request, "dashboard/incidents.html", _ctx(request, "incidents", "Archives des incidents"))


def assistant(request):
    return render(request, "dashboard/assistant.html", _ctx(request, "assistant", "AI Assistant"))


def history(request):
    return render(request, "dashboard/history.html", _ctx(request, "history", "History & Statistics"))


def history_export_csv(request):
    """GET /history/export/csv/?from=&to=  -> fichier CSV (compatible Excel FR)."""
    qs, d_from, d_to = api.filtered_measures(request)
    name = "smartsense_mesures"
    if d_from:
        name += f"_{d_from:%Y%m%d}"
    if d_to:
        name += f"_{d_to:%Y%m%d}"

    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{name}.csv"'
    response.write("﻿")  # BOM : Excel affiche correctement les accents

    def fr(v):
        return "" if v is None else str(round(v, 1)).replace(".", ",")

    writer = csv.writer(response, delimiter=";")
    writer.writerow(["id", "date_heure", "temperature_C", "humidite_pct"])
    tz = timezone.get_current_timezone()
    for m in qs.order_by("dt", "id").values_list("id", "dt", "temp", "hum").iterator():
        id_, dt, temp, hum = m
        writer.writerow([id_, timezone.localtime(dt, tz).strftime("%Y-%m-%d %H:%M:%S") if dt else "",
                         fr(temp), fr(hum)])
    return response


def history_print(request):
    """GET /history/print/?from=&to=  -> rapport imprimable (Enregistrer en PDF)."""
    qs, d_from, d_to = api.filtered_measures(request)
    reglages = get_reglages()
    limit = 2000
    rows = list(qs.order_by("-dt", "-id").values("id", "dt", "temp", "hum")[:limit])
    return render(request, "dashboard/history_print.html", {
        "title": "Rapport des mesures",
        "d_from": d_from,
        "d_to": d_to,
        "generated": timezone.now(),
        "summary": api._range_summary(qs),
        "above": qs.filter(filtre_hors_seuils(reglages)).count(),
        "threshold": reglages.temp_max,
        "threshold_min": reglages.temp_min,
        "plage": plage_texte(reglages),
        "rows": rows,
        "truncated": qs.count() > limit,
        "limit": limit,
    })


# ------------------------------------------------------------------ journal et rapports

def _incidents_for_report(qs):
    return qs.prefetch_related("acks__operator", "journal")


def journal(request):
    from incidents.models import JournalEntry
    return render(request, "dashboard/journal.html",
                  _ctx(request, "journal", "Journal", kinds=JournalEntry.KIND_CHOICES))


def journal_export_csv(request):
    """GET /journal/export/csv/?kind=&from=&to=  -> journal complet pour Excel."""
    qs, _, _ = api.filtered_journal(request)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="smartsense_journal.csv"'
    response.write("\ufeff")

    def texte(v):  # un message qui commence par = + - @ ne doit pas devenir une formule Excel
        return "'" + v if v[:1] in ("=", "+", "-", "@", "\t", "\r") else v

    writer = csv.writer(response, delimiter=";")
    writer.writerow(["date_heure", "evenement", "incident", "auteur", "texte"])
    for e in qs.order_by("id").iterator():
        writer.writerow([timezone.localtime(e.created_at).strftime("%Y-%m-%d %H:%M:%S"), e.get_kind_display(),
                         e.incident_id or "", texte(e.author), texte(e.text)])
    return response


def incident_detail(request, incident_id):
    from incidents.models import Incident
    incident = get_object_or_404(_incidents_for_report(Incident.objects.all()), id=incident_id)
    return render(request, "dashboard/incident_detail.html",
                  _ctx(request, "incidents", f"Incident #{incident.id}", incident=incident))


def _report(request, incidents, **extra):
    incidents = list(incidents)
    return render(request, "dashboard/report.html", {
        "incidents": incidents,
        "generated": timezone.now(),
        "author": request.user.operator.name if hasattr(request.user, "operator") else request.user.username,
        "acked": sum(1 for i in incidents if i.acknowledged_at),
        **extra,
    })


def incident_report(request, incident_id):
    """Rapport imprimable d'un incident (Enregistrer en PDF)."""
    from incidents.models import Incident
    get_object_or_404(Incident, id=incident_id)
    return _report(request, _incidents_for_report(Incident.objects.filter(id=incident_id)), single=True)


def period_report(request):
    """Rapport imprimable de tous les incidents d'une période."""
    from incidents.models import Incident
    qs, d_from, d_to = api._between(Incident.objects.all(), "started_at", request)
    total = qs.count()
    limit = 100
    return _report(request, _incidents_for_report(qs.order_by("-started_at")[:limit]),
                   d_from=d_from, d_to=d_to, total=total, truncated=total > limit, limit=limit)


# ------------------------------------------------------------------ notifications du navigateur

def service_worker(request):
    response = render(request, "dashboard/sw.js", content_type="application/javascript")
    response["Cache-Control"] = "no-cache"
    return response


def manifest(request):
    """Permet d'ajouter l'application à l'écran d'accueil (obligatoire sur iPhone pour les notifications)."""
    return JsonResponse({
        "name": "SmartSense AI", "short_name": "SmartSense", "start_url": "/", "display": "standalone",
        "background_color": "#041c24", "theme_color": "#041c24",
        "icons": [{"src": static(f"dashboard/img/icon-{n}.png"), "sizes": f"{n}x{n}", "type": "image/png"}
                  for n in (192, 512)],
    }, content_type="application/manifest+json")
