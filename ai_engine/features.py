"""
Calcul des variables (features) en Python pur, IDENTIQUE au notebook Colab
(section 3 « Création des variables »).

Un point = (dt, temp, hum), dans l'ordre chronologique.
"""
import math
import statistics

WINDOW = 5          # meme valeur que FENETRE dans le notebook
MIN_HISTORY = 6     # il faut 5 points pour les moyennes glissantes + 3 retards + 1 difference


def features_at(points, i, window=WINDOW):
    """Variables de la mesure i (necessite i >= window et i >= 3)."""
    dt, temp, hum = points[i]
    temps = [p[1] for p in points[i - window + 1:i + 1]]
    hums = [p[2] for p in points[i - window + 1:i + 1]]
    hour = dt.hour + dt.minute / 60          # heure UTC, comme dans le notebook
    return {
        "temp": temp,
        "hum": hum,
        "temp_diff": temp - points[i - 1][1],
        "hum_diff": hum - points[i - 1][2],
        "temp_roll_mean": statistics.fmean(temps),
        "temp_roll_std": statistics.pstdev(temps),
        "hum_roll_mean": statistics.fmean(hums),
        "temp_lag1": points[i - 1][1],
        "temp_lag2": points[i - 2][1],
        "temp_lag3": points[i - 3][1],
        "hour_sin": math.sin(2 * math.pi * hour / 24),
        "hour_cos": math.cos(2 * math.pi * hour / 24),
    }


def vector(feats, names):
    """Met les variables dans l'ordre attendu par le modele."""
    return [feats[n] for n in names]
