# Appel téléphonique sans Internet

```
Température hors seuils → ESP8266 → Wi-Fi local "ColdChain" → ancien Android (MacroDroid) → appel normal → ton téléphone
```

Le Wi-Fi « ColdChain » est créé par la carte : pas de box, pas d'Internet, pas de données cellulaires.
L'Android doit seulement capter le réseau mobile. Le téléphone appelé reçoit un appel ordinaire.

## Il faut

- un ancien Android qui marche, branché à son chargeur
- une carte SIM **différente** de celle du téléphone à appeler, avec du crédit d'appel

## 1. Préparer l'Android (une seule fois)

1. Installer **MacroDroid** depuis le Play Store (Internet nécessaire juste pour ça).
2. Créer une macro :
   - **Déclencheur** : « HTTP Server Request », identifiant `appel`, port `8080`
   - **Action** : passer un appel, vers ton numéro au format `+212...`
   - **Contrainte** : aucune
3. Autoriser MacroDroid à téléphoner et à s'afficher par-dessus les autres applis.
4. Désactiver l'économie de batterie pour MacroDroid.

## 2. Téléverser le sketch

`arduino/smartsense_esp8266/smartsense_esp8266.ino`. Tu peux changer `APPEL_WIFI_PASSWORD` (8 caractères minimum).

## 3. Connecter l'Android

Wi-Fi **ColdChain**, mot de passe `frigo12345`. S'il affiche « pas d'accès à Internet », choisir **rester connecté**.

## 4. Tester

Moniteur série à 115200 bauds : taper `a` puis Entrée. Le téléphone doit sonner.

| Message du moniteur série | Cause |
|---|---|
| `code 200` et ça sonne | tout marche |
| `code 200` mais pas d'appel | autorisation d'appel, crédit ou réseau mobile de l'Android |
| `code 404` | l'identifiant MacroDroid n'est pas `appel` |
| `code -1` | macro désactivée, MacroDroid fermé ou port différent de 8080 |
| `aucun Android connecté` | l'Android a quitté le Wi-Fi ColdChain |

## Règles

- La carte appelle à la première mesure hors seuils, **une seule fois par incident**.
- Si l'Android ne répond pas, elle réessaie toutes les 30 s tant que la température reste hors seuils.
- Les seuils viennent de `/admin/` et restent en mémoire dans la carte, même après une coupure de courant.
- Sans PC ni Internet, la carte continue de mesurer et d'appeler. Ces mesures ne sont pas enregistrées dans l'application.
- L'appel est noté dans le journal quand le serveur est joignable. La carte ne sait pas si quelqu'un a décroché.
- Le simulateur ne déclenche pas d'appel : c'est la vraie carte qui décide.
