"""Enregistrement d'une mesure, qu'elle arrive par MQTT ou par POST /post/."""
import math

from .models import Dht11


class MesureInvalide(ValueError):
    pass


def verifier(temp, hum):
    if isinstance(temp, bool) or isinstance(hum, bool):
        raise MesureInvalide("temp et hum doivent être des nombres")
    temp, hum = float(temp), float(hum)
    if not (math.isfinite(temp) and math.isfinite(hum)):
        raise MesureInvalide("valeur non numérique")
    if not (-40 <= temp <= 85 and 0 <= hum <= 100):
        raise MesureInvalide(f"valeur impossible : temp={temp}, hum={hum}")
    return temp, hum


def enregistrer_mesure(temp, hum):
    temp, hum = verifier(temp, hum)
    mesure = Dht11.objects.create(temp=temp, hum=hum)
    print(f">>> Mesure recue : temp = {temp} hum = {hum}", flush=True)
    # La mesure reste enregistrée même si le système d'alertes plante.
    try:
        from notifications.services import check_measure
        check_measure(mesure)
    except Exception as e:
        print(">>> Erreur systeme d'alertes :", e, flush=True)
    return mesure
