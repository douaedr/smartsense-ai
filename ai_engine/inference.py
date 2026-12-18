"""
Execution des modeles entraines dans Google Colab, en Python pur (sans NumPy).

Les fichiers JSON (ai_engine/models_json/) contiennent chaque arbre :
  left / right   : index des enfants (-1 = feuille)
  feature        : variable testee au noeud
  threshold      : seuil du test  (x[feature] <= threshold -> gauche)
  value          : valeur predite a la feuille (Random Forest)
  n_samples      : nombre d'echantillons au noeud (Isolation Forest)

Le calcul est identique a scikit-learn (verifie dans la derniere cellule du notebook).
"""
import json
import math
import struct
from pathlib import Path

MODELS_DIR = Path(__file__).resolve().parent / "models_json"
ANOMALY_FILE = MODELS_DIR / "isolation_forest.json"
PREDICTION_FILE = MODELS_DIR / "random_forest.json"

EULER = 0.5772156649015329
_cache = {}


def _load(path):
    """Charge un modele JSON (mis en cache, recharge si le fichier change)."""
    if not path.exists():
        return None
    mtime = path.stat().st_mtime
    cached = _cache.get(path)
    if cached and cached[0] == mtime:
        return cached[1]
    with path.open(encoding="utf-8") as f:
        model = json.load(f)
    _cache[path] = (mtime, model)
    return model


def anomaly_model():
    return _load(ANOMALY_FILE)


def prediction_model():
    return _load(PREDICTION_FILE)


def _f32(v):
    """scikit-learn compare les valeurs en float32 dans les arbres : on fait pareil."""
    return struct.unpack("f", struct.pack("f", float(v)))[0]


def _leaf(tree, x):
    """Descend l'arbre jusqu'a une feuille. Renvoie (index_feuille, profondeur)."""
    left, right, feat, thr = tree["left"], tree["right"], tree["feature"], tree["threshold"]
    i = 0
    depth = 0
    while left[i] != -1:
        i = left[i] if x[feat[i]] <= thr[i] else right[i]
        depth += 1
    return i, depth


def _avg_path(n):
    """Longueur moyenne d'un chemin dans un arbre binaire de recherche (formule d'Isolation Forest)."""
    if n <= 1:
        return 0.0
    if n == 2:
        return 1.0
    return 2.0 * (math.log(n - 1) + EULER) - 2.0 * (n - 1) / n


def anomaly_score(model, x):
    """
    Score de decision Isolation Forest (identique a decision_function de scikit-learn).
    < 0 : anomalie ; plus le score est negatif, plus le point est inhabituel.
    """
    x = [_f32(v) for v in x]
    total = 0.0
    for tree, feats in zip(model["trees"], model["estimators_features"]):
        xs = [x[j] for j in feats]
        i, depth = _leaf(tree, xs)
        total += depth + _avg_path(tree["n_samples"][i])
    s = 2.0 ** (-total / (len(model["trees"]) * _avg_path(model["max_samples"])))
    return -s - model["offset"]


def predict(model, x):
    """Prediction Random Forest : moyenne des valeurs des feuilles."""
    x = [_f32(v) for v in x]
    trees = model["trees"]
    return sum(t["value"][_leaf(t, x)[0]] for t in trees) / len(trees)
