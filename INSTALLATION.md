# Installation sur Windows, dans l'ordre

1. Installer et ouvrir **Docker Desktop**. Extraire ce dossier sur le Bureau (`Desktop\SmartSense_v3`).
2. PowerShell **administrateur** (libère le port 1883) :

```powershell
Stop-Service mosquitto; Set-Service mosquitto -StartupType Manual
```

3. PowerShell normal :

```powershell
cd "$env:USERPROFILE\Desktop\SmartSense_v3"
Copy-Item ..\SmartSense\.env .env
Add-Content .env "`r`nADMIN_PASSWORD=`r`nOPERATEURS_PASSWORD=`r`nMQTT_PASSWORD="
notepad .env
```

Remplir les 3 dernières lignes (lettres et chiffres, 8 caractères minimum) et enregistrer.
Si l'ancien `.env` n'existe pas : `Copy-Item .env.example .env`, puis tout remplir.

4. Lancer :

```powershell
docker compose up -d --build
docker compose ps
```

`broker`, `web` et `mesures` doivent être « Up ».

- Opérateurs `op01`, `op02`, `op03` : http://localhost:8000
- Administrateur `admin` : http://localhost:8000/admin/

5. Tester sans la carte (envoie de vraies alertes) :

```powershell
docker compose exec mesures python tools/simulateur.py --mqtt --temp 30 --count 7 --interval 3
docker compose exec mesures python tools/simulateur.py --mqtt --temp 22 --count 1
```

6. Ouvrir le sketch dans Arduino IDE, remplir `WIFI_PASSWORD`, `MQTT_HOST` (IP du PC, `ipconfig`), `MQTT_PASSWORD`
   (le même que dans `.env`) et `NUMERO_APPEL`, puis téléverser.
7. Préparer l'appel : `APPEL_TELEPHONE.md`.

Pour la démo, mettre l'intervalle à **10 secondes** dans `/admin/`, puis remettre **20 minutes**.
