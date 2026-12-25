"""
Services IA de SmartSense AI :
  - analyse d'une serie de mesures (anomalies + predictions)
  - score de risque environnemental (0-100)
  - recommandations intelligentes
  - alertes IA (anomalie, alerte preventive) sur tous les canaux

Alerte preventive (TP Machine Learning Cold Chain, option A) : la mesure actuelle est normale,
mais la prevision sort des seuils. Les modeles ont ete entraines avec UNE MESURE PAR MINUTE.
Quand le capteur mesure beaucoup moins souvent (20 min par exemple), leurs entrees n'ont plus
le meme sens : on ne les utilise pas, et la prevision a +15 min vient de la tendance des
trois dernieres mesures.
"""
import statistics
from datetime import timedelta

from DHT.models import Dht11
from reglages.services import get_reglages, hors_seuils, plage_texte

from . import features as F
from . import inference


HORIZON_TENDANCE_MIN = 15   # comme dans le TP
ECART_MAX_CADENCE = 5       # modele utilisable jusqu'a 5 fois son rythme d'entrainement


def cadence_secondes(pts):
    """Ecart median entre les 6 dernieres mesures."""
    recents = pts[-6:]
    ecarts = [(b[0] - a[0]).total_seconds() for a, b in zip(recents, recents[1:])]
    return statistics.median(ecarts) if ecarts else None


def modeles_adaptes(pts, modele):
    cadence = cadence_secondes(pts)
    if not modele or cadence is None:
        return bool(modele)
    return cadence <= ECART_MAX_CADENCE * float(modele.get("sampling_seconds") or 60)


def prevision_tendance(pts, minutes=HORIZON_TENDANCE_MIN):
    """Droite des moindres carres sur les 3 dernieres mesures, prolongee de `minutes`."""
    pts = pts[-3:]
    if len(pts) < 3:
        return None
    x = [(p[0] - pts[-1][0]).total_seconds() / 60 for p in pts]
    if len(set(x)) < 2:
        return None
    pente, origine = statistics.linear_regression(x, [p[1] for p in pts])
    return origine + pente * minutes


def _points(limit):
    qs = (Dht11.objects.exclude(temp__isnull=True).exclude(hum__isnull=True).exclude(dt__isnull=True)
          .order_by("-dt", "-id").values_list("dt", "temp", "hum")[:limit])
    return list(qs)[::-1]


def models_status():
    """Infos sur les modeles charges (affichees sur la page AI Analytics)."""
    iso, rf = inference.anomaly_model(), inference.prediction_model()

    def common(m):
        return {
            "trained_at": m.get("trained_at"),
            "data_source": m.get("data_source"),
            "n_rows": m.get("n_rows"),
            "period_start": m.get("period_start"),
            "period_end": m.get("period_end"),
            "n_trees": len(m.get("trees", [])),
        }

    return {
        "anomaly": None if iso is None else {
            **common(iso), "features": iso["features"], "contamination": iso.get("contamination"),
        },
        "prediction": None if rf is None else {
            **common(rf), "features": rf["features"],
            "horizon_steps": rf["horizon_steps"], "horizon_minutes": rf["horizon_minutes"],
            "metrics": rf.get("metrics"), "baseline_metrics": rf.get("baseline_metrics"),
            "feature_importances": rf.get("feature_importances"),
            "n_train": rf.get("n_train"), "n_test": rf.get("n_test"),
        },
    }


def analyze_series(limit=200):
    """
    Applique les deux modeles a chacune des `limit` dernieres mesures.
    Renvoie une liste de dicts : dt, temp, hum, anomaly_score, is_anomaly, pred, pred_dt, methode.
    """
    iso, rf = inference.anomaly_model(), inference.prediction_model()
    pts = _points(limit + F.MIN_HISTORY)
    adaptes = modeles_adaptes(pts, iso or rf)
    if not adaptes:
        iso = rf = None
    window = (iso or rf or {}).get("window", F.WINDOW)
    horizon_min = rf["horizon_minutes"] if rf else None

    out = []
    for i in range(len(pts)):
        dt, temp, hum = pts[i]
        row = {"dt": dt, "temp": temp, "hum": hum,
               "anomaly_score": None, "is_anomaly": False, "pred": None, "pred_dt": None, "methode": None}
        if i >= max(window, 3):
            f = F.features_at(pts, i, window)
            if iso:
                s = inference.anomaly_score(iso, F.vector(f, iso["features"]))
                row["anomaly_score"] = s
                row["is_anomaly"] = s < 0
            if rf:
                row["pred"] = inference.predict(rf, F.vector(f, rf["features"]))
                row["pred_dt"] = dt + timedelta(minutes=horizon_min)
                row["methode"] = "Random Forest"
        out.append(row)

    if out and not adaptes:
        prev = prevision_tendance(pts)
        if prev is not None:
            out[-1].update(pred=prev, methode="Tendance",
                           pred_dt=pts[-1][0] + timedelta(minutes=HORIZON_TENDANCE_MIN))
    return out[-limit:]


def risk_score(temp, pred, is_anomaly, threshold):
    """
    Score de risque environnemental 0-100 :
      - 25 pts : proximite de la temperature actuelle avec le seuil
      - 60 pts : proximite de la temperature PREDITE avec le seuil
      - 15 pts : anomalie detectee
    """
    def near(v):  # 0 a 5 degres sous le seuil -> 0..1
        return max(0.0, min(1.0, (v - (threshold - 5)) / 5))

    score = 25 * near(temp)
    if pred is not None:
        score += 60 * near(pred)
    else:
        score += 60 * near(temp)
    if is_anomaly:
        score += 15
    if hors_seuils(temp):
        # Seuil deja depasse : le risque est eleve quoi que predise le modele.
        score = max(score, 85)
    score = round(min(100.0, score))
    level = "faible" if score < 30 else ("modéré" if score < 60 else "élevé")
    return score, level


def recommendations(last, threshold, trend_per_hour=None):
    """Recommandations coherentes avec la derniere analyse."""
    recs = []
    temp, hum, pred = last["temp"], last["hum"], last.get("pred")

    if temp > threshold:
        recs.append(("critical", "Température au-dessus du seuil",
                     f"{temp:.1f} °C > {threshold:g} °C : aérer la pièce, éloigner les sources de chaleur "
                     "et vérifier la climatisation."))
    elif hors_seuils(temp):
        recs.append(("critical", "Température en dessous du seuil bas",
                     f"{temp:.1f} °C : risque de gel des produits, vérifier le réglage du frigo."))
    elif pred is not None and hors_seuils(pred):
        recs.append(("warning", "Alerte préventive",
                     f"La température devrait atteindre {pred:.1f} °C : vérifier la porte et le frigo dès maintenant."))
    elif temp > threshold - 2:
        recs.append(("warning", "Température proche du seuil",
                     f"{temp:.1f} °C : surveiller l'évolution dans les prochaines minutes."))

    if last.get("is_anomaly"):
        recs.append(("warning", "Comportement inhabituel détecté",
                     "Le modèle Isolation Forest signale une mesure anormale : vérifier le capteur "
                     "(position, câblage), une porte ou fenêtre ouverte, ou une source de chaleur proche."))

    if hum > 70:
        recs.append(("warning", "Humidité élevée",
                     f"{hum:.0f} % : ventiler la pièce pour limiter la condensation et les moisissures."))
    elif hum < 30:
        recs.append(("info", "Air sec", f"{hum:.0f} % : envisager un humidificateur."))

    if trend_per_hour is not None and trend_per_hour > 1 and temp <= threshold:
        recs.append(("info", "Tendance à la hausse",
                     f"La température augmente d'environ {trend_per_hour:.1f} °C/h."))

    if not recs:
        recs.append(("ok", "Conditions normales",
                     "Température et humidité dans les valeurs attendues. Aucune action nécessaire."))
    return [{"level": lv, "title": t, "text": tx} for lv, t, tx in recs]


# ------------------------------------------------------------------ alertes IA

def check_ai(measure):
    """
    Appele a chaque nouvelle mesure (POST /post/).
    Declenche une alerte si :
      - Isolation Forest detecte une anomalie,
      - la prevision sort des seuils alors que la mesure actuelle est encore normale (alerte preventive).
    Le cooldown s'applique par type d'alerte.
    """
    from notifications.models import Alert
    from notifications.services import dispatch_alert

    series = analyze_series(limit=1)
    if not series:
        return []
    last = series[-1]
    reglages = get_reglages()
    sent = []

    if last["is_anomaly"]:
        msg = (f"Anomalie detectee par l'IA (Isolation Forest) : temperature {last['temp']} C, "
               f"humidite {last['hum']} %, score {last['anomaly_score']:.3f}.")
        a = dispatch_alert(Alert.TYPE_ANOMALY, Alert.SEVERITY_WARNING, "Anomalie IA detectee", msg, measure)
        if a:
            sent.append(a)

    if last["pred"] is not None and hors_seuils(last["pred"], reglages) and not hors_seuils(last["temp"], reglages):
        minutes = (last["pred_dt"] - last["dt"]).total_seconds() / 60
        msg = (f"Alerte preventive : la temperature est normale ({last['temp']} C) mais devrait atteindre "
               f"{last['pred']:.1f} C dans {minutes:.0f} min (plage {plage_texte(reglages)}). "
               f"Methode : {last['methode']}.")
        a = dispatch_alert(Alert.TYPE_PREDICTION, Alert.SEVERITY_WARNING, "Alerte preventive", msg, measure)
        if a:
            sent.append(a)

    return sent
