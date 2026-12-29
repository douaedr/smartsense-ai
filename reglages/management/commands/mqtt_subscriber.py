"""
python manage.py mqtt_subscriber

  - s'abonne à  sensors/+/dht11          (la carte publie {"temp": .., "hum": ..})
  - s'abonne à  sensors/+/appel          (la carte a appelé le téléphone : journal)
  - publie sur  devices/<carte>/cmd/config  (message conservé) l'intervalle et les seuils choisis dans /admin/

La réception (thread de paho) met les messages dans une file ; le traitement (base de
données, alertes) se fait dans la boucle principale. Un envoi de mail lent ne coupe donc
pas la connexion au broker.
"""
import json
import queue

import paho.mqtt.client as mqtt
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import close_old_connections

from DHT.miroir import copier
from DHT.services import MesureInvalide, enregistrer_mesure, verifier
from incidents.services import log_appel
from reglages.services import config_carte


class Command(BaseCommand):
    help = "Reçoit les mesures par MQTT et envoie l'intervalle à la carte."

    def handle(self, *args, **options):
        messages = queue.Queue(maxsize=1000)
        etat = {"config_a_publier": True}

        def on_connect(client, userdata, flags, reason_code, properties):
            if reason_code.is_failure:
                print(">>> MQTT refusé :", reason_code, flush=True)
                return
            print(">>> MQTT connecté", flush=True)
            client.subscribe([(settings.MQTT_TOPIC_MESURES, 1), (settings.MQTT_TOPIC_APPEL, 1)])
            etat["config_a_publier"] = True

        def on_disconnect(client, userdata, flags, reason_code, properties):
            print(">>> MQTT déconnecté, nouvelle tentative automatique :", reason_code, flush=True)

        def on_message(client, userdata, msg):
            if msg.retain:
                return  # ancienne mesure conservée par le broker : déjà enregistrée
            try:
                messages.put_nowait((msg.topic, msg.payload))
            except queue.Full:
                print(">>> File MQTT pleine : mesure ignorée", flush=True)

        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="smartsense-django")
        if settings.MQTT_USER:
            client.username_pw_set(settings.MQTT_USER, settings.MQTT_PASSWORD)
        client.on_connect, client.on_disconnect, client.on_message = on_connect, on_disconnect, on_message
        client.reconnect_delay_set(1, 30)
        client.connect_async(settings.MQTT_HOST, settings.MQTT_PORT, keepalive=60)
        client.loop_start()

        dernier = None
        try:
            while True:
                try:
                    topic, payload = messages.get(timeout=2)
                except queue.Empty:
                    topic = None
                close_old_connections()
                try:
                    if topic:
                        self.traiter(topic, payload)
                    config = config_carte()
                    if client.is_connected() and (etat["config_a_publier"] or config != dernier):
                        etat["config_a_publier"] = False
                        client.publish(settings.MQTT_TOPIC_CONFIG, json.dumps(config),
                                       qos=1, retain=True)
                        dernier = config
                        print(f">>> Réglages envoyés à la carte : {config}", flush=True)
                except Exception as e:  # une erreur ne doit jamais arrêter la surveillance
                    print(">>> Erreur subscriber :", repr(e), flush=True)
        except KeyboardInterrupt:
            pass
        finally:
            client.loop_stop()
            client.disconnect()

    @staticmethod
    def traiter(topic, payload):
        try:
            data = json.loads(payload)
            if topic.endswith("/appel"):
                log_appel(float(data["temp"]))
            else:
                temp, hum = verifier(data["temp"], data["hum"])
                copier(temp, hum)  # avant les alertes, dont l'envoi peut etre lent
                enregistrer_mesure(temp, hum)
        except (ValueError, KeyError, TypeError, MesureInvalide) as e:
            print(f">>> Message ignoré sur {topic} : {e!r}", flush=True)
