# SmartSense AI — Surveillance des frigos de laboratoire (ESP8266 + DHT11 + Django)

L'ESP8266 lit le DHT11 et envoie `{"temp", "hum"}` sur `POST /post/`. Django enregistre la mesure, ouvre un incident si la température dépasse le seuil, prévient les opérateurs par niveau (Gmail, Telegram, ntfy), et le tableau de bord affiche mesures, alertes, incidents, historique et analyses IA (Isolation Forest + Random Forest exécutés en Python pur).

## Arborescence

```
manage.py              requirements.txt      .env.example
projet/                réglages Django (settings.py lit le fichier .env)
DHT/                   modèle Dht11 + API /post/ et /list/
dashboard/             pages et API JSON du tableau de bord (connexion obligatoire)
notifications/         alertes Gmail / Telegram / ntfy + historique
incidents/             incidents, opérateurs, escalade niveaux 1-2-3
ai_engine/             modèles IA (JSON exportés de Colab) + assistant
tools/simulateur.py    envoie de fausses mesures (tests sans carte)
arduino/               sketch ESP8266
```

## 1. Lancer en local (Windows, PowerShell)

```powershell
cd "$env:USERPROFILE\Desktop\SmartSense"
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
py -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env          # puis remplir .env (ou reprendre l'ancien .env)
python manage.py migrate
python manage.py createsuperuser   # seulement si la base est neuve
python manage.py runserver 0.0.0.0:8000
```

Ouvrir http://127.0.0.1:8000/ et se connecter.

Test sans carte (2e terminal, venv activé) :

```powershell
python tools\simulateur.py --count 20 --interval 2
python tools\simulateur.py --chaud --interval 3      # déclenche alertes + incident
```

Ajouter `--key VOTRE_CLE` si `DEVICE_API_KEY` est rempli dans `.env`.

## 2. Carte ESP8266

1. Câblage : DHT11 DATA → D1, VCC → 3V3, GND → GND.
2. Arduino IDE : carte « NodeMCU 1.0 (ESP-12E Module) », bibliothèques « DHT sensor library » + « Adafruit Unified Sensor ».
3. Ouvrir `arduino/smartsense_esp8266/smartsense_esp8266.ino`, modifier `WIFI_SSID`, `WIFI_PASSWORD`, `SERVER_URL`, `DEVICE_API_KEY`.
   - Local : `http://IP_DU_PC:8000/post/` (IP via `ipconfig`, PC et ESP sur le même partage de connexion, pare-feu port 8000 ouvert).
   - En ligne : `https://IDENTIFIANT.pythonanywhere.com/post/`.
4. Téléverser, ouvrir le moniteur série à 115200 bauds : chaque envoi doit afficher `code HTTP 201`.

| Code | Cause |
|---|---|
| 201 | OK |
| 403 | `DEVICE_API_KEY` différente entre le sketch et `.env` |
| 400 | `ALLOWED_HOSTS` ne contient pas l'adresse utilisée |
| -1 | serveur injoignable : IP, pare-feu, serveur arrêté, pas le même réseau |

## 3. Déployer sur PythonAnywhere (compte gratuit)

**Sur le PC** — publier le code sur GitHub (`.env` et `db.sqlite3` sont exclus par `.gitignore`) :

```powershell
git init
git add .
git commit -m "SmartSense AI - version finale"
git branch -M main
git remote add origin https://github.com/IDENTIFIANT_GITHUB/smartsense-ai.git
git push -u origin main
```

**Sur PythonAnywhere → Consoles → Bash :**

```bash
git clone https://github.com/IDENTIFIANT_GITHUB/smartsense-ai.git
cd smartsense-ai
mkvirtualenv --python=python3.13 smartsense
pip install -r requirements.txt
cp .env.example .env
nano .env        # DEBUG=False, ALLOWED_HOSTS=IDENTIFIANT.pythonanywhere.com,
                 # CSRF_TRUSTED_ORIGINS=https://IDENTIFIANT.pythonanywhere.com, secrets, DEVICE_API_KEY
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py createsuperuser
```

**Onglet Web :**

1. Add a new web app → Manual configuration → Python 3.13.
2. Virtualenv : `/home/IDENTIFIANT/.virtualenvs/smartsense`
3. Source code : `/home/IDENTIFIANT/smartsense-ai`
4. Static files : URL `/static/` → Directory `/home/IDENTIFIANT/smartsense-ai/staticfiles`
5. Ouvrir le fichier WSGI et remplacer tout son contenu par :

```python
import os
import sys

path = "/home/IDENTIFIANT/smartsense-ai"
if path not in sys.path:
    sys.path.insert(0, path)

os.environ["DJANGO_SETTINGS_MODULE"] = "projet.settings"

from django.core.wsgi import get_wsgi_application
application = get_wsgi_application()
```

6. Reload. Ouvrir `https://IDENTIFIANT.pythonanywhere.com/`. En cas d'erreur : onglet Web → *Error log*.

**Mise à jour après une modification :** `git push` sur le PC, puis sur PythonAnywhere :

```bash
workon smartsense
cd ~/smartsense-ai && git pull
python manage.py migrate && python manage.py collectstatic --noinput
```

puis Reload dans l'onglet Web.

Limites du compte gratuit : Gmail (smtp.gmail.com) est autorisé ; Telegram est sur la liste autorisée mais pas garanti ; ntfy.sh peut être bloqué. Le canal qui échoue est noté « Échec » sur la page Smart Alerts, sans bloquer les autres.

## 4. Réglages (.env)

| Variable | Rôle |
|---|---|
| `ALERT_TEMP_THRESHOLD` | seuil d'alerte (°C), défaut 25 |
| `ALERT_COOLDOWN_MINUTES` | délai minimal entre deux alertes du même type (mettre 1–2 pour la démo) |
| `INCIDENT_LEVEL2_AFTER` / `INCIDENT_LEVEL3_AFTER` | nombre d'alertes avant de prévenir le niveau 2 / 3 |
| `DEVICE_API_KEY` | clé que l'ESP envoie dans l'en-tête `X-API-KEY` |

## 5. Réentraîner l'IA sur de vraies mesures

```powershell
python manage.py export_csv --output mesures_reelles.csv
```

Charger le CSV dans le notebook Colab, réexécuter, copier `isolation_forest.json` et `random_forest.json` dans `ai_engine/models_json/`, redémarrer le serveur.
