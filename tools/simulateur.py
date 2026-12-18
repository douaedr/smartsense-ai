"""
Simulateur DHT11 pour SmartSense AI (developpement uniquement).

Envoie des mesures realistes sur /post/, exactement comme le ferait l'ESP8266.
N'utilise que la bibliotheque standard Python (pas de NumPy).

ATTENTION : ces donnees sont SIMULEES. Elles servent a tester l'interface.
Elles ne doivent pas servir a entrainer les modeles IA presentes au jury.

Exemples (depuis le dossier qui contient manage.py, serveur Django lance) :
    python tools\\simulateur.py                  -> 1 mesure toutes les 5 s, temperatures normales
    python tools\\simulateur.py --interval 2     -> 1 mesure toutes les 2 s
    python tools\\simulateur.py --count 30       -> s'arrete apres 30 mesures
    python tools\\simulateur.py --chaud          -> depasse le seuil (DECLENCHE LES ALERTES)
    python tools\\simulateur.py --key MA_CLE     -> si DEVICE_API_KEY est rempli dans .env
    python tools\\simulateur.py --url https://IDENTIFIANT.pythonanywhere.com/post/ --key MA_CLE
"""
import argparse
import json
import math
import random
import time
import urllib.error
import urllib.request


def envoyer(url, temp, hum, key=""):
    body = json.dumps({"temp": temp, "hum": hum}).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if key:
        headers["X-API-KEY"] = key
    req = urllib.request.Request(url, data=body, method="POST", headers=headers)
    with urllib.request.urlopen(req, timeout=60) as rep:
        return rep.status


def main():
    p = argparse.ArgumentParser(description="Simulateur DHT11 -> /post/")
    p.add_argument("--url", default="http://127.0.0.1:8000/post/")
    p.add_argument("--interval", type=float, default=5.0, help="secondes entre deux mesures")
    p.add_argument("--count", type=int, default=0, help="nombre de mesures (0 = infini)")
    p.add_argument("--key", default="", help="valeur de DEVICE_API_KEY si elle est definie dans .env")
    p.add_argument("--chaud", action="store_true",
                   help="fait monter la temperature au-dessus de 25 C (declenche les alertes)")
    args = p.parse_args()

    print("=== Simulateur SmartSense AI (donnees SIMULEES) ===")
    print(f"Cible : {args.url} | intervalle : {args.interval} s | Ctrl + C pour arreter")
    if args.chaud:
        print("Mode --chaud : la temperature va depasser le seuil, des alertes vont partir.")

    i = 0
    try:
        while args.count == 0 or i < args.count:
            # Variation lente (sinusoide) + petit bruit, comme une vraie piece.
            base = 22.0 + 1.8 * math.sin(i / 20.0)
            if args.chaud:
                base = 24.0 + min(i * 0.25, 6.0)
            temp = round(base + random.uniform(-0.3, 0.3), 1)
            hum = round(50.0 + 8.0 * math.sin(i / 25.0 + 1.0) + random.uniform(-1.0, 1.0), 1)

            try:
                code = envoyer(args.url, temp, hum, args.key)
                print(f"[{i + 1}] temp={temp} C  hum={hum} %  -> HTTP {code}")
            except urllib.error.HTTPError as e:
                print(f"[{i + 1}] Refuse par le serveur : HTTP {e.code} (cle --key correcte ?)")
            except urllib.error.URLError as e:
                print(f"[{i + 1}] Erreur : serveur injoignable ({e}). Le serveur Django est-il lance ?")
            except (TimeoutError, OSError) as e:
                print(f"[{i + 1}] Pas de reponse a temps ({e}). On continue.")

            i += 1
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\nSimulateur arrete.")


if __name__ == "__main__":
    main()
