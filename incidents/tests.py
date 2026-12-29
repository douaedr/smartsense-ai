"""python manage.py test"""
import json
from datetime import timedelta
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.utils import timezone

from DHT.models import Dht11
from DHT.services import MesureInvalide, enregistrer_mesure
from notifications.models import Alert, AlertDelivery, PushSubscription
from reglages.services import get_reglages

from .models import Incident, IncidentAck, JournalEntry, Operator

SANS_CANAUX = dict(EMAIL_HOST_USER="", EMAIL_HOST_PASSWORD="", TELEGRAM_TOKEN="", NTFY_TOPIC="",
                   INCIDENT_LEVEL2_AFTER=3, INCIDENT_LEVEL3_AFTER=6, ALERT_COOLDOWN_MINUTES=0)


@override_settings(**SANS_CANAUX)
class Base(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("admin", "", "x")
        self.ops = []
        for n in (1, 2, 3):
            u = User.objects.create_user(f"op0{n}", password="x")
            self.ops.append(Operator.objects.create(user=u, name=f"op0{n}", level=n))

    def login(self, n):
        self.client.force_login(self.ops[n - 1].user)

    def post(self, url, data):
        return self.client.post(url, json.dumps(data), content_type="application/json")


class IncidentTests(Base):
    def test_ouverture_escalade_et_cloture_automatique(self):
        for i in range(7):
            enregistrer_mesure(30, 50)
            inc = Incident.objects.get()
            self.assertEqual(inc.level, 1 if i < 3 else 2 if i < 6 else 3)
        enregistrer_mesure(22, 50)
        inc.refresh_from_db()
        self.assertEqual((inc.status, inc.alert_count, inc.temp_max), ("closed", 7, 30))
        kinds = list(JournalEntry.objects.values_list("kind", flat=True))
        self.assertEqual((kinds[0], kinds[-1]), ("ouverture", "cloture"))
        self.assertEqual(kinds.count("notification"), 3)

    def test_seuil_bas(self):
        enregistrer_mesure(1, 50)
        self.assertEqual(Incident.objects.get().temp_min, 1)
        enregistrer_mesure(2, 50)  # la limite elle-même est normale
        self.assertEqual(Incident.objects.get().status, "closed")

    def test_accuse_arrete_escalade_et_ne_se_fait_qu_une_fois(self):
        enregistrer_mesure(30, 50)
        url = f"/api/incidents/{Incident.objects.get().id}/ack/"
        self.login(1)
        self.assertEqual(self.post(url, {"acknowledged": False, "comment": "x"}).status_code, 400)
        self.assertEqual(self.post(url, {"acknowledged": True, "comment": ""}).status_code, 200)
        self.assertEqual(self.post(url, {"acknowledged": True, "comment": "Porte fermée"}).status_code, 200)
        self.assertEqual(self.post(url, {"acknowledged": True, "comment": "autre"}).status_code, 400)
        self.post(url, {"acknowledged": False})
        ack = IncidentAck.objects.get(operator=self.ops[0])
        self.assertTrue(ack.acknowledged)
        self.assertEqual(ack.comment, "Porte fermée")
        for _ in range(8):
            enregistrer_mesure(30, 50)
        self.assertEqual(Incident.objects.get().level, 1)
        self.login(3)  # les autres opérateurs peuvent encore accuser
        self.assertEqual(self.post(url, {"acknowledged": True, "comment": "Vu"}).status_code, 200)
        self.assertEqual(JournalEntry.objects.filter(kind="accuse").count(), 2)

    def test_mesures_impossibles_refusees(self):
        for t, h in ((float("nan"), 50), (500, 50), (20, 120), ("abc", 50), (True, 50)):
            with self.assertRaises((MesureInvalide, ValueError)):
                enregistrer_mesure(t, h)
        self.assertEqual(Dht11.objects.count(), 0)


class AccesTests(Base):
    def test_admin_hors_de_l_application(self):
        self.client.force_login(self.admin)
        for url in ("/", "/journal/", "/incidents/", "/analytics/"):
            self.assertRedirects(self.client.get(url), "/admin/")
        self.assertEqual(self.client.get("/api/stats/").status_code, 403)
        self.assertEqual(self.post("/api/messages/", {"text": "x"}).status_code, 403)
        self.assertFalse(IncidentAck.objects.exists())

    def test_admin_gere_comptes_et_reglages(self):
        self.client.force_login(self.admin)
        page = self.client.get("/admin/").content.decode()
        self.assertIn("/admin/auth/user/", page)
        self.assertIn("/admin/reglages/reglages/", page)
        self.assertNotIn("/admin/incidents/", page)
        r = self.client.post("/admin/auth/user/add/", {
            "username": "op04", "usable_password": "true", "password1": "Frigo-2026!", "password2": "Frigo-2026!",
            "operator-TOTAL_FORMS": 1, "operator-INITIAL_FORMS": 0, "operator-MIN_NUM_FORMS": 0,
            "operator-MAX_NUM_FORMS": 1, "operator-0-name": "op04", "operator-0-role": "Technicien",
            "operator-0-level": 2, "operator-0-email": "", "operator-0-telegram_chat_id": ""})
        self.assertEqual(r.status_code, 302, r.content.decode()[:3000])
        self.assertEqual(Operator.objects.get(name="op04").user.username, "op04")
        self.assertRedirects(self.client.get("/admin/reglages/reglages/"), "/admin/reglages/reglages/1/change/")
        r = self.client.post("/admin/reglages/reglages/1/change/",
                             {"temp_min": "2", "temp_max": "8", "intervalle": "30", "unite": "s"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual((get_reglages().temp_max, get_reglages().intervalle_secondes), (8, 30))
        r = self.client.post("/admin/reglages/reglages/1/change/",
                             {"temp_min": "9", "temp_max": "8", "intervalle": "2", "unite": "s"})
        self.assertEqual(r.status_code, 200)  # refusé
        self.assertEqual(get_reglages().temp_max, 8)

    def test_operateur_pas_dans_admin(self):
        self.login(1)
        self.assertEqual(self.client.get("/admin/").status_code, 302)

    def test_compte_desactive_sort_de_l_escalade(self):
        u = self.ops[0].user
        u.is_active = False
        u.save()
        enregistrer_mesure(30, 50)
        self.assertFalse(IncidentAck.objects.filter(operator=self.ops[0]).exists())

    def test_meme_dashboard_et_pages(self):
        enregistrer_mesure(30, 50)
        i = Incident.objects.get().id
        for n in (1, 2, 3):
            self.login(n)
            for url in ("/", "/journal/", "/incidents/", f"/incidents/{i}/", f"/incidents/{i}/rapport/",
                        "/journal/rapport/", "/journal/rapport/?from=2026-02-31", "/journal/export/csv/", "/alerts/",
                        "/history/", "/history/print/", "/analytics/", "/assistant/", "/sw.js",
                        "/manifest.webmanifest", "/api/stats/", "/api/analytics/", "/api/push/"):
                self.assertEqual(self.client.get(url).status_code, 200, url)
        self.assertContains(self.client.get("/"), "threshold: 25.0")

    @override_settings(DEVICE_API_KEY="", DEBUG=False)
    def test_post_http_ferme_sans_cle(self):
        self.assertEqual(self.post("/post/", {"temp": 22, "hum": 50}).status_code, 403)
        self.login(1)
        self.assertEqual(self.post("/post/", {"temp": 22, "hum": 50}).status_code, 201)
        self.assertEqual(self.post("/post/", {"temp": 22}).status_code, 400)


class MessagesTests(Base):
    def test_message_journalise_et_rattache_a_l_incident(self):
        enregistrer_mesure(30, 50)
        self.login(1)
        r = self.post("/api/messages/", {"text": " =Je vérifie <b>la porte</b> "})
        self.assertEqual(r.status_code, 201)
        m = r.json()["message"]
        self.assertEqual((m["author"], m["incident"]), ("op01", Incident.objects.get().id))
        self.assertRegex(m["time"], r"^\d\dh\d\d$")
        self.assertEqual(self.post("/api/messages/", {"text": "  "}).status_code, 400)
        self.login(2)
        self.assertEqual(len(self.client.get("/api/messages/").json()["messages"]), 1)
        self.assertNotContains(self.client.get(f"/incidents/{m['incident']}/rapport/"), "<b>la porte")
        self.assertIn("'=Je vérifie", self.client.get("/journal/export/csv/").content.decode())


class NotificationsTests(Base):
    CLES = {"p256dh": "BOgcg0yxqBAoZtdsBr9iU6vF4dHe0E8zHjWxhQ5b1bO7m5m3cYhVwE8qgq0m0uZ8oZ0", "auth": "abcdefghijklmnop"}

    def test_abonnement_et_envoi(self):
        self.login(1)
        for url in ("http://fcm.googleapis.com/a", "https://exemple.com/a", "https://127.0.0.1/a"):
            r = self.post("/api/push/", {"subscription": {"endpoint": url, "keys": self.CLES}})
            self.assertEqual(r.status_code, 400)
        r = self.post("/api/push/", {"subscription": {"endpoint": "https://fcm.googleapis.com/fcm/send/a", "keys": self.CLES}})
        self.assertEqual(r.status_code, 201)
        with mock.patch("notifications.webpush.webpush") as envoi:
            enregistrer_mesure(30, 50)
        self.assertEqual(envoi.call_count, 1)  # op01 seulement : les autres ne sont pas abonnés
        self.assertEqual(AlertDelivery.objects.get(channel="webpush").status, "sent")

    def test_abonnement_expire_supprime(self):
        from pywebpush import WebPushException
        PushSubscription.objects.create(user=self.ops[0].user, endpoint="https://fcm.googleapis.com/x", p256dh="a", auth="b")
        erreur = WebPushException("fini", response=mock.Mock(status_code=410))
        with mock.patch("notifications.webpush.webpush", side_effect=erreur):
            enregistrer_mesure(30, 50)
        self.assertFalse(PushSubscription.objects.exists())

    @override_settings(TELEGRAM_TOKEN="123:SECRET", TELEGRAM_CHAT_ID="1")
    def test_jeton_telegram_masque(self):
        with mock.patch("notifications.services.telebot.TeleBot", side_effect=RuntimeError("url bot123:SECRET/send")):
            enregistrer_mesure(30, 50)
        self.assertTrue(AlertDelivery.objects.filter(status="failed").exists())
        self.assertFalse(AlertDelivery.objects.filter(error__contains="SECRET").exists())


class PreventiveTests(Base):
    def mesures(self, temps, minutes):
        now = timezone.now()
        for k, t in enumerate(temps):
            m = Dht11.objects.create(temp=t, hum=50)
            Dht11.objects.filter(pk=m.pk).update(dt=now - timedelta(minutes=minutes * (len(temps) - k)))

    def test_alerte_preventive_a_20_minutes(self):
        self.mesures([20, 22], 20)
        enregistrer_mesure(24, 50)  # +2 °C toutes les 20 min -> 25,5 °C dans 15 min
        a = Alert.objects.get(alert_type="prediction")
        self.assertIn("25.5", a.message)
        self.assertFalse(Incident.objects.exists())

    def test_temperature_stable_sans_alerte(self):
        self.mesures([22, 22.1, 21.9, 22, 22.1, 22], 20)
        enregistrer_mesure(22, 70)
        self.assertFalse(Alert.objects.exists())


class AppelTests(Base):
    def test_appel_dans_le_journal_de_l_incident(self):
        from reglages.management.commands.mqtt_subscriber import Command
        Command.traiter("sensors/esp8266-001/dht11", b'{"temp":30,"hum":50}')
        Command.traiter("sensors/esp8266-001/appel", b'{"temp":30}')
        Command.traiter("sensors/esp8266-001/appel", b'{"temp":null}')
        e = JournalEntry.objects.get(kind="appel")
        self.assertEqual((e.incident, e.author), (Incident.objects.get(), "Système"))
        self.assertEqual(Dht11.objects.count(), 1)
        self.login(1)
        self.assertContains(self.client.get(f"/incidents/{e.incident_id}/"), "Appel téléphonique passé")

    def test_seuils_envoyes_a_la_carte(self):
        from reglages.services import config_carte
        self.assertEqual(config_carte(), {"interval_s": 1200, "temp_min": 2, "temp_max": 25})


class AgeTests(Base):
    def test_hors_ligne_apres_deux_mesures_manquees(self):
        self.login(1)
        m = Dht11.objects.create(temp=22, hum=50)
        for minutes, code in ((35, "normal"), (45, "offline")):
            Dht11.objects.filter(pk=m.pk).update(dt=timezone.now() - timedelta(minutes=minutes))
            self.assertEqual(self.client.get("/api/stats/").json()["status"]["code"], code)


class SitePublicTests(TestCase):
    """Copie des mesures vers le site public et acces a l'API."""

    def test_miroir_desactive_par_defaut(self):
        from DHT import miroir
        with self.settings(MIROIR_URL=""), mock.patch("DHT.miroir.requests.post") as post:
            miroir.copier(22, 50)
        post.assert_not_called()

    def test_miroir_envoie_la_cle_et_supporte_une_panne(self):
        import requests
        from DHT import miroir
        with self.settings(MIROIR_URL="https://exemple.test/post/", MIROIR_CLE="cle"):
            with mock.patch("DHT.miroir.requests.post") as post:
                post.return_value.status_code = 201
                self.assertTrue(miroir.envoyer(22, 50))
                self.assertEqual(post.call_args.kwargs["headers"], {"X-API-KEY": "cle"})
            with mock.patch("DHT.miroir.requests.post", side_effect=requests.ConnectionError):
                self.assertFalse(miroir.envoyer(22, 50))

    def test_mesure_mqtt_copiee_et_enregistree(self):
        from DHT.models import Dht11
        from reglages.management.commands.mqtt_subscriber import Command
        with mock.patch("reglages.management.commands.mqtt_subscriber.copier") as copier:
            Command.traiter("sensors/esp8266-001/dht11", b'{"temp":22,"hum":50}')
            Command.traiter("sensors/esp8266-001/dht11", b'{"temp":999,"hum":50}')
        copier.assert_called_once_with(22.0, 50.0)
        self.assertEqual(Dht11.objects.count(), 1)

    def test_liste_et_envoi_fermes_au_public_et_aux_comptes_de_consultation(self):
        from django.contrib.auth.models import User
        self.assertEqual(self.client.get("/list/").status_code, 403)
        User.objects.create_user("jury", password="consultation-9")
        self.client.login(username="jury", password="consultation-9")
        self.assertEqual(self.client.get("/list/").status_code, 200)
        self.assertEqual(self.client.get("/").status_code, 200)
        with self.settings(DEVICE_API_KEY="cle"):
            r = self.client.post("/post/", {"temp": 22, "hum": 50}, content_type="application/json")
        self.assertEqual(r.status_code, 403)


class DnsSecoursTests(TestCase):
    def test_secours_seulement_si_le_dns_echoue(self):
        import socket
        from projet import dns_secours as d

        def normal(host, port, *args):
            if host == "93.184.215.14":
                return [("ok", host, port)]
            raise socket.gaierror(-3, "Temporary failure in name resolution")

        with mock.patch.object(d, "_normal", side_effect=normal), \
                mock.patch.object(d, "demander", return_value=["93.184.215.14"]) as demander:
            self.assertEqual(d.getaddrinfo("exemple.test", 443), [("ok", "93.184.215.14", 443)])
            for nom in ("broker", "10.0.0.1"):
                with self.assertRaises(socket.gaierror):
                    d.getaddrinfo(nom, 1883)
        demander.assert_called_once_with("exemple.test")
