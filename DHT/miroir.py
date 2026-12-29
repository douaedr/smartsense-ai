"""
Copie des mesures vers le site public (POST /post/ avec la cle X-API-KEY).

L'envoi se fait dans un thread : si Internet est coupe ou lent, la surveillance locale
et les alertes continuent normalement. Une mesure non envoyee n'est pas renvoyee.
"""
import queue
import threading

import requests
from django.conf import settings

_file = queue.Queue(maxsize=20)
_thread = None


def envoyer(temp, hum):
    """Un envoi. True si le site public a enregistre la mesure."""
    try:
        r = requests.post(settings.MIROIR_URL, json={"temp": temp, "hum": hum},
                          headers={"X-API-KEY": settings.MIROIR_CLE}, timeout=15, allow_redirects=False)
    except requests.RequestException as e:
        print(">>> Site public injoignable :", type(e).__name__, flush=True)
        return False
    if r.status_code != 201:
        print(f">>> Site public : mesure refusee, code {r.status_code}", flush=True)
        return False
    print(">>> Mesure copiee sur le site public", flush=True)
    return True


def _boucle():
    while True:
        envoyer(*_file.get())


def copier(temp, hum):
    """Met la mesure dans la file d'envoi. Ne fait rien si MIROIR_URL est vide."""
    global _thread
    if not settings.MIROIR_URL:
        return
    if _thread is None:
        _thread = threading.Thread(target=_boucle, daemon=True)
        _thread.start()
    try:
        _file.put_nowait((temp, hum))
    except queue.Full:
        print(">>> Site public : mesure non copiee (file pleine)", flush=True)
