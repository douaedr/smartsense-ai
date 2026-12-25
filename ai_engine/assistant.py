"""
Assistant SmartSense AI (sans LLM).

Principe :
  1. On reconnait l'intention de la question (mots-cles, francais, sans accents).
  2. On interroge la base Django (mesures Dht11, alertes).
  3. On construit la reponse UNIQUEMENT a partir des resultats.
     -> l'assistant ne peut pas inventer de mesures.

Calculs en Python pur (module statistics), sans NumPy.
"""
import re
import statistics
import unicodedata
from datetime import datetime, time as dtime, timedelta

from django.db.models import Avg, Count, Max, Min
from django.utils import timezone

from DHT.models import Dht11
from reglages.services import filtre_hors_seuils, get_reglages, hors_seuils, plage_texte

UNITS = {"temp": "°C", "hum": "%"}
NAMES = {"temp": "température", "hum": "humidité"}


# ------------------------------------------------------------------ outils

def normalize(text):
    text = text.lower().replace("’", "'")
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c))


def _valid():
    return Dht11.objects.exclude(temp__isnull=True).exclude(hum__isnull=True).exclude(dt__isnull=True)


def _threshold():
    return get_reglages().temp_max


def _fmt(v, metric):
    return f"{v:.1f} {UNITS[metric]}" if v is not None else "--"


def _fmt_dt(dt):
    return timezone.localtime(dt).strftime("%d/%m/%Y à %H:%M")


def _ago(dt):
    s = int((timezone.now() - dt).total_seconds())
    if s < 60:
        return f"il y a {s} s"
    if s < 3600:
        return f"il y a {s // 60} min"
    if s < 86400:
        return f"il y a {s // 3600} h {(s % 3600) // 60:02d}"
    return f"il y a {s // 86400} jour(s)"


def _has(q, *patterns):
    return any(re.search(p, q) for p in patterns)


def detect_period(q):
    """Renvoie (libelle, debut, fin) selon les mots de la question."""
    now = timezone.now()
    today0 = timezone.localtime(now).replace(hour=0, minute=0, second=0, microsecond=0)
    if "hier" in q:
        return "hier", today0 - timedelta(days=1), today0
    if "aujourd" in q or "ce jour" in q:
        return "aujourd'hui", today0, None
    if _has(q, r"semaine", r"7 ?jours"):
        return "les 7 derniers jours", now - timedelta(days=7), None
    if _has(q, r"\bmois\b", r"30 ?jours"):
        return "les 30 derniers jours", now - timedelta(days=30), None
    if _has(q, r"derniere heure", r"\b1 ?h\b", r"une heure"):
        return "la dernière heure", now - timedelta(hours=1), None
    if _has(q, r"tout l'historique", r"depuis le debut", r"\btout\b"):
        return "tout l'historique", None, None
    return "les dernières 24 h", now - timedelta(hours=24), None


def _period_qs(start, end):
    qs = _valid()
    if start is not None:
        qs = qs.filter(dt__gte=start)
    if end is not None:
        qs = qs.filter(dt__lt=end)
    return qs


def _metric(q):
    return "hum" if "humid" in q else "temp"


def _window_points(minutes=60, fallback=30):
    """Points recents pour les tendances : la derniere heure (>= 5 points) sinon les 30 derniers."""
    since = timezone.now() - timedelta(minutes=minutes)
    pts = list(_valid().filter(dt__gte=since).order_by("dt").values_list("dt", "temp", "hum"))
    label = "la dernière heure"
    if len(pts) < 5:
        pts = list(_valid().order_by("-dt").values_list("dt", "temp", "hum")[:fallback])[::-1]
        label = f"les {len(pts)} dernières mesures"
    return pts, label


def _slope_per_hour(points, idx=1):
    """Pente (unite par heure) par regression lineaire simple, en Python pur."""
    if len(points) < 3:
        return None
    t0 = points[0][0]
    xs = [(p[0] - t0).total_seconds() / 3600 for p in points]
    ys = [p[idx] for p in points]
    mx, my = statistics.mean(xs), statistics.mean(ys)
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0:
        return None
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den


def _no_data():
    return "Je n'ai encore **aucune mesure** dans la base. Branchez le capteur ou lancez le simulateur, puis reposez la question."


# ------------------------------------------------------------------ intentions

def intent_help(q):
    return ("Je suis l'assistant **SmartSense AI**. Je réponds à partir des mesures réelles de la base. Vous pouvez me demander :\n"
            "• la température ou l'humidité **actuelle**\n"
            "• le **maximum**, le **minimum** ou la **moyenne** (aujourd'hui, hier, 7 jours…)\n"
            "• si la température est **stable**\n"
            "• s'il y a un **risque de dépasser** le seuil\n"
            "• les **anomalies** ou les **alertes** récentes\n"
            "• un **résumé des dernières 24 h**")


def intent_current(q):
    m = _valid().order_by("-dt", "-id").first()
    if m is None:
        return _no_data()
    th = _threshold()
    state = "hors des seuils ⚠️" if hors_seuils(m.temp) else ("proche du seuil" if m.temp > th - 2 else "dans la normale")
    return (f"Dernière mesure ({_fmt_dt(m.dt)}, {_ago(m.dt)}) :\n"
            f"• Température : **{_fmt(m.temp, 'temp')}** — {state} (seuil {th:g} °C)\n"
            f"• Humidité : **{_fmt(m.hum, 'hum')}**")


def _extreme(q, kind):
    metric = _metric(q)
    label, start, end = detect_period(q)
    qs = _period_qs(start, end)
    order = f"-{metric}" if kind == "max" else metric
    m = qs.order_by(order, "-dt").first()
    if m is None:
        return f"Aucune mesure sur **{label}**."
    word = "maximale" if kind == "max" else "minimale"
    return (f"La {NAMES[metric]} {word} sur {label} est de **{_fmt(getattr(m, metric), metric)}**, "
            f"mesurée le {_fmt_dt(m.dt)} ({qs.count()} mesures analysées).")


def intent_max(q):
    return _extreme(q, "max")


def intent_min(q):
    return _extreme(q, "min")


def intent_avg(q):
    label, start, end = detect_period(q)
    agg = _period_qs(start, end).aggregate(t=Avg("temp"), h=Avg("hum"), n=Count("id"))
    if not agg["n"]:
        return f"Aucune mesure sur **{label}**."
    return (f"Moyennes sur {label} ({agg['n']} mesures) :\n"
            f"• Température : **{_fmt(agg['t'], 'temp')}**\n"
            f"• Humidité : **{_fmt(agg['h'], 'hum')}**")


def intent_count(q):
    label, start, end = detect_period(q)
    n = _period_qs(start, end).count()
    return f"J'ai **{n} mesure(s)** sur {label} ({_valid().count()} au total dans la base)."


def stability_text(points, label):
    temps = [p[1] for p in points]
    sd = statistics.pstdev(temps)
    slope = _slope_per_hour(points)
    if slope is None:
        return None
    amp = max(temps) - min(temps)
    minutes = max((points[-1][0] - points[0][0]).total_seconds() / 60, 1)
    change = temps[-1] - temps[0]

    if sd < 0.5 and abs(slope) < 0.5:
        verdict = "**stable** ✅"
    elif slope >= 0.5:
        verdict = "**en hausse** 📈"
    elif slope <= -0.5:
        verdict = "**en baisse** 📉"
    else:
        verdict = "**variable** (fluctuations sans tendance nette)"

    # Vitesse exprimee a l'echelle de la duree reelle observee
    if minutes < 60:
        duree = f"{minutes:.0f} min"
        rate = f"{slope / 60:+.2f} °C par minute"
    else:
        duree = f"{minutes / 60:.1f} h"
        rate = f"{slope:+.2f} °C par heure"

    return (f"Sur {label} ({len(points)} mesures, {duree}), la température est {verdict}.\n"
            f"• Variation : {change:+.1f} °C ({rate})\n"
            f"• Écart-type : {sd:.2f} °C · amplitude : {amp:.1f} °C")


def intent_stability(q):
    points, label = _window_points()
    if len(points) < 3:
        return "Il me faut au moins 3 mesures récentes pour évaluer la stabilité."
    return stability_text(points, label)


def intent_risk(q):
    th = _threshold()
    points, label = _window_points()
    if len(points) < 3:
        return "Il me faut au moins 3 mesures récentes pour estimer un risque."
    current = points[-1][1]
    slope = _slope_per_hour(points)
    method = ("\n_Méthode : extrapolation de la tendance linéaire récente. "
              "La page AI Analytics affiche la prévision utilisée pour les alertes préventives._")
    if current > th:
        return f"La température est **déjà au-dessus du seuil** : {current:.1f} °C > {th:g} °C. ⚠️" + method
    if slope is None or slope <= 0.05:
        return (f"**Risque faible** : la température actuelle est de {current:.1f} °C et la tendance sur {label} "
                f"est stable ou en baisse ({(slope or 0):+.2f} °C/h). Pas de dépassement de {th:g} °C attendu à court terme." + method)
    hours = (th - current) / slope
    eta = timezone.localtime(timezone.now() + timedelta(hours=hours)).strftime("%H:%M")
    if hours <= 1:
        level = "**Risque élevé** 🔴"
    elif hours <= 6:
        level = "**Risque modéré** 🟠"
    else:
        level = "**Risque faible** 🟢"
    rate = f"{slope / 60:+.2f} °C/min" if abs(slope) >= 6 else f"{slope:+.2f} °C/h"
    delay = f"{hours * 60:.0f} min" if hours < 1 else f"{hours:.1f} h"
    return (f"{level} : à {rate}, la température ({current:.1f} °C) atteindrait {th:g} °C "
            f"dans environ **{delay}** (vers {eta}) si la tendance continue." + method)


def intent_anomaly(q):
    label, start, end = detect_period(q)
    pts = list(_period_qs(start, end).order_by("dt").values_list("dt", "temp", "hum"))
    if len(pts) < 10:
        pts = list(_valid().order_by("-dt").values_list("dt", "temp", "hum")[:200])[::-1]
        label = f"les {len(pts)} dernières mesures"
    if len(pts) < 10:
        return "Il me faut au moins 10 mesures pour rechercher des anomalies."

    found = []
    for idx, name in ((1, "temp"), (2, "hum")):
        vals = [p[idx] for p in pts]
        mean, sd = statistics.mean(vals), statistics.pstdev(vals)
        if sd == 0:
            continue
        for p in pts:
            z = abs(p[idx] - mean) / sd
            if z > 2.5:
                found.append((z, p[0], name, p[idx], mean))
    found.sort(key=lambda f: -f[0])

    jumps = []
    for a, b in zip(pts, pts[1:]):
        if abs(b[1] - a[1]) >= 3:
            jumps.append((b[0], a[1], b[1]))

    note = ("\n_Détection statistique (score z > 2,5 et sauts brusques ≥ 3 °C). "
            "Le modèle Isolation Forest prendra le relais à l'étape 5._")
    if not found and not jumps:
        return f"**Aucune anomalie** détectée sur {label} ({len(pts)} mesures) : les valeurs restent proches de leur comportement habituel." + note

    lines = [f"J'ai repéré des valeurs inhabituelles sur {label} ({len(pts)} mesures) :"]
    for z, dt, name, val, mean in found[:3]:
        lines.append(f"• {_fmt_dt(dt)} : {NAMES[name]} de **{_fmt(val, name)}** alors que la moyenne est de "
                     f"{_fmt(mean, name)} (écart de {z:.1f} écarts-types)")
    for dt, before, after in jumps[:2]:
        lines.append(f"• {_fmt_dt(dt)} : saut brusque de température de {before:.1f} à **{after:.1f} °C**")
    lines.append("Causes possibles : source de chaleur proche du capteur, porte ou fenêtre ouverte, ou erreur de lecture du DHT11.")
    return "\n".join(lines) + note


def intent_alerts(q):
    try:
        from notifications.models import Alert
    except Exception:
        return "Le module d'alertes n'est pas disponible."
    since = timezone.now() - timedelta(hours=24)
    n24 = Alert.objects.filter(created_at__gte=since).count()
    last = Alert.objects.prefetch_related("deliveries").order_by("-created_at").first()
    if last is None:
        return "**Aucune alerte** n'a encore été déclenchée."
    chans = ", ".join(f"{d.get_channel_display()} {'✓' if d.status == 'sent' else '✗'}" for d in last.deliveries.all())
    return (f"**{n24} alerte(s)** sur les dernières 24 h ({Alert.objects.count()} au total).\n"
            f"Dernière alerte : **{last.title}** ({last.get_severity_display()}) le {_fmt_dt(last.created_at)}, "
            f"température {_fmt(last.temp, 'temp')}.\n"
            f"Canaux : {chans or '—'}")


def intent_summary(q):
    since = timezone.now() - timedelta(hours=24)
    qs = _valid().filter(dt__gte=since)
    agg = qs.aggregate(n=Count("id"), tmin=Min("temp"), tmax=Max("temp"), tavg=Avg("temp"),
                       hmin=Min("hum"), hmax=Max("hum"), havg=Avg("hum"))
    if not agg["n"]:
        return "Aucune mesure sur les dernières 24 h. " + intent_current(q)
    above = qs.filter(filtre_hors_seuils()).count()
    lines = [
        f"**Résumé des dernières 24 h** ({agg['n']} mesures) :",
        f"• Température : moyenne **{_fmt(agg['tavg'], 'temp')}**, min {_fmt(agg['tmin'], 'temp')}, max {_fmt(agg['tmax'], 'temp')}",
        f"• Humidité : moyenne **{_fmt(agg['havg'], 'hum')}**, min {_fmt(agg['hmin'], 'hum')}, max {_fmt(agg['hmax'], 'hum')}",
        f"• Mesures hors de la plage {plage_texte()} : **{above}**",
    ]
    try:
        from notifications.models import Alert
        lines.append(f"• Alertes envoyées : **{Alert.objects.filter(created_at__gte=since).count()}**")
    except Exception:
        pass
    points, label = _window_points()
    st = stability_text(points, label) if len(points) >= 3 else None
    if st:
        lines.append("")

        lines.append(st)
    return "\n".join(lines)


def intent_unknown(q):
    return ("Je n'ai pas bien compris la question. Essayez par exemple :\n"
            "• « Quelle est la température actuelle ? »\n"
            "• « Quelle était la température maximale aujourd'hui ? »\n"
            "• « La température est-elle stable ? »\n"
            "• « Fais-moi un résumé des dernières 24 heures »")


# Ordre important : du plus specifique au plus general.
INTENTS = [
    ("help", (r"^(bonjour|salut|hello|coucou|aide|help)\b", r"que (peux|sais)[- ]tu", r"qui es[- ]tu"), intent_help),
    ("summary", (r"resume", r"bilan", r"synthese", r"recap"), intent_summary),
    ("alerts", (r"alerte",), intent_alerts),
    ("anomaly", (r"anomal", r"aberrant", r"inhabituel", r"bizarre"), intent_anomaly),
    ("risk", (r"risque", r"depass", r"prevision", r"predi", r"va (monter|augmenter)", r"futur"), intent_risk),
    ("stability", (r"stabl", r"vari", r"tendance", r"evolu"), intent_stability),
    ("count", (r"combien de mesure", r"nombre de mesure"), intent_count),
    ("max", (r"\bmax", r"plus (haute|elevee|chaud)", r"\bpic\b", r"record"), intent_max),
    ("min", (r"\bmin(imum|imale|imal)?\b", r"plus (basse|faible|froid)"), intent_min),
    ("avg", (r"moyen",), intent_avg),
    ("current", (r"actuel", r"maintenant", r"en ce moment", r"derniere mesure", r"il fait combien",
                 r"temperature", r"humidite", r"quelle temp"), intent_current),
]


def answer(question):
    q = normalize(question.strip())
    for name, patterns, fn in INTENTS:
        if _has(q, *patterns):
            return {"intent": name, "answer": fn(q)}
    return {"intent": "unknown", "answer": intent_unknown(q)}
