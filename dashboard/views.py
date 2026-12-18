import csv

from django.conf import settings
from django.http import HttpResponse, HttpResponseForbidden
from django.shortcuts import render
from django.utils import timezone

from . import api


def _ctx(request, page, title, **extra):
    """Contexte commun : page active, titre, seuil, opérateur connecté et ses droits."""
    from incidents.services import get_operator, is_manager
    ctx = {
        "page": page,
        "title": title,
        "threshold": getattr(settings, "ALERT_TEMP_THRESHOLD", 25.0),
        "me": get_operator(request.user),
        "is_manager": is_manager(request.user),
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
    return render(request, "dashboard/incidents.html", _ctx(request, "incidents", "Incidents & Opérateurs"))


def operators(request):
    from incidents.services import is_manager
    if not is_manager(request.user):
        return HttpResponseForbidden("Page réservée au responsable.")
    return render(request, "dashboard/operators.html", _ctx(request, "operators", "Opérateurs & comptes"))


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
    threshold = float(getattr(settings, "ALERT_TEMP_THRESHOLD", 25.0))
    limit = 2000
    rows = list(qs.order_by("-dt", "-id").values("id", "dt", "temp", "hum")[:limit])
    return render(request, "dashboard/history_print.html", {
        "title": "Rapport des mesures",
        "d_from": d_from,
        "d_to": d_to,
        "generated": timezone.now(),
        "summary": api._range_summary(qs),
        "above": qs.filter(temp__gt=threshold).count(),
        "threshold": threshold,
        "rows": rows,
        "truncated": qs.count() > limit,
        "limit": limit,
    })
