"""
Django settings for projet project (SmartSense AI).

Tous les reglages qui changent entre le PC et le serveur (serveur)
sont lus dans le fichier .env (voir .env.example). Ce fichier n'est jamais
envoye sur GitHub.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")

# Docker : si le DNS du reseau ne repond pas, demander l'adresse en HTTPS (alertes, site public).
if os.getenv("DNS_SECOURS", "").strip() == "1":
    from .dns_secours import activer
    activer()


def env_bool(name, default=False):
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "oui")


def env_list(name, default=""):
    return [v.strip() for v in os.getenv(name, default).split(",") if v.strip()]


# ---- Securite ----
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError("DJANGO_SECRET_KEY manquant : copiez .env.example en .env et remplissez-le.")

# PC : DEBUG=True ; serveur : DEBUG=False
DEBUG = env_bool("DEBUG", True)

# PC : * ; serveur : votre-identifiant.pythonanywhere.com
ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "*")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS")

# Cle partagee avec l'ESP8266 (en-tete X-API-KEY sur POST /post/). Vide = pas de controle.
DEVICE_API_KEY = os.getenv("DEVICE_API_KEY", "")


# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'DHT',
    'dashboard',
    'notifications',
    'ai_engine',
    'incidents',
    'reglages',
    'rest_framework',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',  # fichiers static servis par Django (Docker)
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'projet.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'projet.wsgi.application'


# Database

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        # Docker : /data/db.sqlite3 (volume partage par le site et le subscriber MQTT)
        'NAME': os.getenv("DB_PATH") or BASE_DIR / 'db.sqlite3',
        'OPTIONS': {
            'timeout': 20,
            'transaction_mode': 'IMMEDIATE',
            # WAL : seulement avec Docker (disque local). Il ne marche pas sur un disque reseau (PythonAnywhere).
            'init_command': ('PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;' if os.getenv("DB_PATH")
                             else 'PRAGMA journal_mode=DELETE;'),
        },
    }
}

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'


# Password validation

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]


# Internationalization
# Les dates sont stockees en UTC dans la base ; l'affichage se fait a l'heure du Maroc.

LANGUAGE_CODE = 'fr'  # /admin/ en francais ; nombres passes au JavaScript : filtre unlocalize
TIME_ZONE = 'Africa/Casablanca'
USE_I18N = True
USE_TZ = True


# Static files
# STATIC_ROOT : dossier rempli par "python manage.py collectstatic" (pendant la construction de l'image Docker).

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'


# ---- Alertes Gmail ----
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = "smtp.gmail.com"
EMAIL_PORT = 587
EMAIL_USE_TLS = True
EMAIL_TIMEOUT = 15
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD")

# ---- Alertes Telegram ----
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

# ---- Alertes push iPhone (ntfy) ----
NTFY_TOPIC = os.getenv("NTFY_TOPIC")

# ---- SmartSense AI ----
# Seuils et intervalle : modifiables dans /admin/. ALERT_TEMP_THRESHOLD ne sert qu'au premier demarrage.
ALERT_TEMP_THRESHOLD = float(os.getenv("ALERT_TEMP_THRESHOLD", "25"))
ALERT_COOLDOWN_MINUTES = int(os.getenv("ALERT_COOLDOWN_MINUTES", "10"))
INCIDENT_LEVEL2_AFTER = int(os.getenv("INCIDENT_LEVEL2_AFTER", "3"))
INCIDENT_LEVEL3_AFTER = int(os.getenv("INCIDENT_LEVEL3_AFTER", "6"))

# ---- MQTT ----
MQTT_HOST = os.getenv("MQTT_HOST", "127.0.0.1")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_USER = os.getenv("MQTT_USER", "")
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD", "")
MQTT_TOPIC_MESURES = os.getenv("MQTT_TOPIC_MESURES", "sensors/+/dht11")
MQTT_TOPIC_APPEL = os.getenv("MQTT_TOPIC_APPEL", "sensors/+/appel")
MQTT_TOPIC_CONFIG = os.getenv("MQTT_TOPIC_CONFIG", "devices/esp8266-001/cmd/config")

# ---- Site public (facultatif) ----
# Chaque mesure recue par MQTT est aussi envoyee a ce site (ex. https://identifiant.pythonanywhere.com/post/).
MIROIR_URL = os.getenv("MIROIR_URL", "").strip()
MIROIR_CLE = os.getenv("MIROIR_CLE", "").strip()   # = DEVICE_API_KEY du site public

# ---- Notifications du navigateur (pywebpush) ----
VAPID_KEY_FILE = Path(os.getenv("VAPID_KEY_FILE") or BASE_DIR / "vapid_private.pem")
VAPID_EMAIL = EMAIL_HOST_USER or "admin@example.com"
