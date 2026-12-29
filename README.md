# SmartSense AI — Surveillance des frigos de laboratoire (ESP8266 + DHT11 + MQTT + Django)

```
ESP8266 + DHT11 --MQTT--> Mosquitto (broker) --> Django "mesures" --> base de données --> Django "web" (dashboard)
       ^                        |                        |
       +- intervalle, seuils ---+                        +--> Gmail, Telegram, ntfy, navigateur (pywebpush)
```

La carte passe aussi un **appel téléphonique sans Internet** avec un module GSM SIM900A : voir [APPEL_TELEPHONE.md](APPEL_TELEPHONE.md).
Installation pas à pas sur Windows : [INSTALLATION.md](INSTALLATION.md).

## Qui fait quoi

| Compte | Accès | Rôle |
|---|---|---|
| admin | `/admin/` seulement | crée et désactive les comptes, change les seuils et l'intervalle de mesure |
| op01, op02, op03 | même dashboard pour tous | courbes, un accusé + un commentaire par incident, messages, journal, rapports |

Personne ne clôture un incident : il se ferme seul quand la température revient dans la plage.
Un compte créé sans profil opérateur peut seulement consulter.

## 1. Lancer (Docker Desktop)

```powershell
copy .env.example .env     # puis remplir ADMIN_PASSWORD, OPERATEURS_PASSWORD, MQTT_PASSWORD, DJANGO_SECRET_KEY
docker compose up -d --build
docker compose ps
```

Application : http://localhost:8000 · Administration : http://localhost:8000/admin/

Si un service Mosquitto est déjà installé sur Windows, l'arrêter (PowerShell administrateur) :
`Stop-Service mosquitto; Set-Service mosquitto -StartupType Manual`

## 2. Tester sans la carte

```powershell
docker compose exec mesures python tools/simulateur.py --mqtt --temp 30 --count 7 --interval 3
docker compose exec mesures python tools/simulateur.py --mqtt --temp 22 --count 1
docker compose logs -f mesures
```

## 3. Carte ESP8266

Bibliothèques : DHT sensor library, Adafruit Unified Sensor, PubSubClient. Dans le sketch : `WIFI_SSID`, `WIFI_PASSWORD`,
`MQTT_HOST` (IP du PC, `ipconfig`), `MQTT_PASSWORD` (celui de `.env`) et `NUMERO_APPEL`. Moniteur série à 115200 bauds.

| Code MQTT | Cause |
|---|---|
| -2 | broker injoignable : IP, pare-feu (port 1883), Docker arrêté |
| 4 ou 5 | `MQTT_PASSWORD` différent de celui de `.env` |

## 4. Lien public et notifications sur téléphone

Les notifications du navigateur marchent sur `http://localhost:8000` ou en HTTPS. Pour un lien HTTPS temporaire :

```powershell
docker compose --profile lien-public up -d
docker compose logs tunnel | Select-String "trycloudflare.com"
```

### Site public permanent (PythonAnywhere)

Le site public garde sa propre base. La carte y envoie directement chaque mesure en HTTPS, même PC éteint : mettre la
`DEVICE_API_KEY` du site dans `SITE_CLE` (sketch). Autre possibilité, sans modifier la carte (ne pas utiliser les deux) : dans le `.env` du PC, `MIROIR_URL` (`https://identifiant.pythonanywhere.com/post/`)
et `MIROIR_CLE` (la `DEVICE_API_KEY` de ce site) y copient chaque mesure reçue par MQTT. Dans le `.env` du site public,
laisser vides les réglages Gmail, Telegram et ntfy, sinon chaque alerte part deux fois.

### Partage de connexion qui bloque les DNS

Si les alertes échouent avec `Temporary failure in name resolution` (Docker Desktop), créer `docker-compose.override.yml` :

```yaml
services:
  web: {dns: [192.168.65.7]}
  mesures: {dns: [192.168.65.7]}
  tunnel: {dns: [192.168.65.7]}
```

### Lien temporaire (tunnel)

Le lien trycloudflare change à chaque redémarrage du tunnel et ne marche que si le PC est allumé.
Sur iPhone : Safari, Partager, « Sur l'écran d'accueil », ouvrir l'icône, puis « Activer les notifications ».

## 5. Alerte préventive

Mesure normale mais prévision hors seuil. Les modèles (Random Forest, Isolation Forest) ont été entraînés avec une mesure
par minute : au-delà de 5 min entre deux mesures, la prévision à +15 min vient de la tendance des 3 dernières mesures.

## 6. Réentraîner l'IA sur de vraies mesures

```powershell
docker compose exec web python manage.py export_csv --output /tmp/mesures_reelles.csv
docker compose cp web:/tmp/mesures_reelles.csv .
```

Charger le CSV dans le notebook Colab, réexécuter, copier `isolation_forest.json` et `random_forest.json` dans `ai_engine/models_json/`, relancer `docker compose up -d --build`.

## Tests automatiques

`docker compose exec web python manage.py test`
