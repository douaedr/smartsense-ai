"""
Notifications dans le navigateur (Web Push), avec la bibliothèque pywebpush.

La paire de clés VAPID identifie notre serveur auprès de Google, Mozilla, Microsoft ou Apple.
Elle est créée toute seule au premier démarrage dans VAPID_KEY_FILE (volume Docker /data).
"""
import json
from urllib.parse import urlsplit

from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from django.conf import settings
from py_vapid import Vapid
from py_vapid.utils import b64urlencode
from pywebpush import WebPushException, webpush

from .models import Alert, PushSubscription

# Seuls les vrais services de notification des navigateurs sont acceptés.
SERVICES = (".googleapis.com", ".push.services.mozilla.com", ".notify.windows.com", ".push.apple.com")


def _vapid():
    path = settings.VAPID_KEY_FILE
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        v = Vapid()
        v.generate_keys()
        v.save_key(str(path))
    return Vapid.from_file(str(path))


def public_key():
    return b64urlencode(_vapid().public_key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint))


def endpoint_ok(url):
    u = urlsplit(url)
    return u.scheme == "https" and bool(u.hostname) and u.hostname.endswith(SERVICES)


def send_webpush(alert, users):
    """Envoie l'alerte à tous les navigateurs abonnés de ces comptes."""
    subs = list(PushSubscription.objects.filter(user_id__in=users))
    data = json.dumps({"title": alert.title, "body": alert.message, "url": "/", "tag": f"alerte-{alert.id}",
                       "critical": alert.severity == Alert.SEVERITY_CRITICAL})
    sent, error = 0, None
    for s in subs:
        try:
            webpush({"endpoint": s.endpoint, "keys": {"p256dh": s.p256dh, "auth": s.auth}},
                    data=data, vapid_private_key=_vapid(), ttl=3600, timeout=10,
                    vapid_claims={"sub": f"mailto:{settings.VAPID_EMAIL}"}, headers={"Urgency": "high"})
            sent += 1
        except WebPushException as e:
            if e.response is not None and e.response.status_code in (404, 410):
                s.delete()  # l'utilisateur a désactivé les notifications sur ce navigateur
            error = e
        except Exception as e:
            error = e
    if not sent:
        raise error or RuntimeError("aucun navigateur abonné")
