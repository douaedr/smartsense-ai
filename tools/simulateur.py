"""
Simulateur DHT11 pour SmartSense AI (developpement uniquement).

Envoie des mesures comme le ferait la carte : par MQTT (--mqtt) ou par POST /post/.

ATTENTION : ces donnees sont SIMULEES. Elles servent a tester l'interface.
Elles ne doivent pas servir a entrainer les modeles IA presentes au jury.

Avec Docker (rien a installer sur le PC) :
    docker compose exec mesures python tools/simulateur.py --mqtt --count 5
    docker compose exec mesures python tools/simulateur.py --mqtt --chaud --interval 3 --count 15
    docker compose exec mesures python tools/simulateur.py --mqtt --temp 22 --count 1   (retour a la normale)
Options : --interval SECONDES, --count N (0 = infini), --chaud, --temp VALEUR, --url, --key
"""
import argparse
import json
import math
import os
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


def envoyer_mqtt(temp, hum):
    import paho.mqtt.publish as publish
    user = os.getenv("MQTT_USER")
    publish.single("sensors/simulateur/dht11", json.dumps({"temp": temp, "hum": hum}), qos=1,
                   hostname=os.getenv("MQTT_HOST", "127.0.0.1"),
                   auth={"username": user, "password": os.getenv("MQTT_PASSWORD", "")} if user else None)


def main():
    p = argparse.ArgumentParser(description="Simulateur DHT11 -> /post/")
    p.add_argument("--url", default="http://127.0.0.1:8000/post/")
    p.add_argument("--interval", type=float, default=5.0, help="secondes entre deux mesures")
    p.add_argument("--count", type=int, default=0, help="nombre de mesures (0 = infini)")
    p.add_argument("--key", default="", help="valeur de DEVICE_API_KEY si elle est definie dans .env")
    p.add_argument("--chaud", action="store_true",
                   help="fait monter la temperature au-dessus de 25 C (declenche les alertes)")
    p.add_argument("--mqtt", action="store_true", help="passe par le broker MQTT, comme la carte")
    p.add_argument("--temp", type=float, help="temperature fixe")
    args = p.parse_args()

    print("=== Simulateur SmartSense AI (donnees SIMULEES) ===")
    print(f"Cible : {'MQTT' if args.mqtt else args.url} | intervalle : {args.interval} s | Ctrl + C pour arreter")
    if args.chaud:
        print("Mode --chaud : la temperature va depasser le seuil, des alertes vont partir.")

    i = 0
    try:
        while args.count == 0 or i < args.count:
            # Variation lente (sinusoide) + petit bruit, comme une vraie piece.
            base = 22.0 + 1.8 * math.sin(i / 20.0)
            if args.chaud:
                base = 24.0 + min(i * 0.25, 6.0)
            temp = args.temp if args.temp is not None else round(base + random.uniform(-0.3, 0.3), 1)
            hum = round(50.0 + 8.0 * math.sin(i / 25.0 + 1.0) + random.uniform(-1.0, 1.0), 1)

            try:
                if args.mqtt:
                    envoyer_mqtt(temp, hum)
                    print(f"[{i + 1}] temp={temp} C  hum={hum} %  -> MQTT", flush=True)
                    i += 1
                    if args.count == 0 or i < args.count:
                        time.sleep(args.interval)
                    continue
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
