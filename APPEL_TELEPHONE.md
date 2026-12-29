# Appel téléphonique sans Internet (module GSM SIM900A)

```
Température hors seuils → ESP8266 → SIM900A (réseau 2G) → appel normal → ton téléphone
```

L'appel ne dépend ni du Wi-Fi, ni d'Internet, ni du PC.

## Câblage (tout éteint)

| SIM900A Mini | Vers |
|---|---|
| 3VT | D6 de la carte |
| 3VR | D5 de la carte |
| GND | GND de la carte |
| VCC5 | +5 V d'une alimentation séparée de 2 A (jamais plus de 5 V, jamais le 3V3 de la carte) |
| GND du connecteur blanc | – de cette alimentation |

Suivre les noms imprimés sur le module, pas la couleur des fils. Visser l'antenne avant d'allumer.
Carte SIM différente de celle du téléphone appelé, avec du crédit, sans code PIN. Réseau 2G nécessaire.

## Tester (moniteur série, 115200 bauds)

1. Dans le sketch, mettre le numéro à appeler dans `NUMERO_APPEL` (`+212...`), puis téléverser.
2. Attendre 1 minute, envoyer `g` : `RESEAU OK`.
3. Envoyer `a` : le téléphone sonne.

| Message | Cause |
|---|---|
| `GSM : pas de reponse` | 5 V, GND commun, ou 3VT et 3VR inversés |
| `carte SIM absente...` | SIM mal insérée ou code PIN actif |
| `PAS DE RESEAU` | antenne, pas de 2G, ou module bloqué pour cette région |
| `RESEAU REFUSE` | SIM, opérateur, ou module bloqué pour cette région |

## Règles

- La carte appelle à la première mesure hors seuils, **une seule fois par incident**.
- Si le téléphone n'a pas sonné, elle réessaie 30 s après, tant que la température reste hors seuils.
- Les seuils viennent de `/admin/` et restent en mémoire dans la carte, même après une coupure de courant.
- L'appel est noté dans le journal quand le serveur est joignable.
- Le simulateur ne déclenche pas d'appel : c'est la vraie carte qui décide.

---

# Plan B : ancien Android

Si le SIM900A n'accepte pas le réseau, téléverser `arduino/plan_b_android/plan_b_android.ino`.

```
Température hors seuils → ESP8266 → Wi-Fi local "ColdChain" → ancien Android (MacroDroid) → appel normal → ton téléphone
```

Le Wi-Fi « ColdChain » est créé par la carte : pas de box, pas d'Internet, pas de données cellulaires.
L'Android doit seulement capter le réseau mobile. Le téléphone appelé reçoit un appel ordinaire.

### Il faut

- un ancien Android qui marche, branché à son chargeur
- une carte SIM **différente** de celle du téléphone à appeler, avec du crédit d'appel

### 1. Préparer l'Android (une seule fois)

1. Installer **MacroDroid** depuis le Play Store (Internet nécessaire juste pour ça).
2. Créer une macro :
   - **Déclencheur** : « HTTP Server Request », identifiant `appel`, port `8080`
   - **Action** : passer un appel, vers ton numéro au format `+212...`
   - **Contrainte** : aucune
3. Autoriser MacroDroid à téléphoner et à s'afficher par-dessus les autres applis.
4. Désactiver l'économie de batterie pour MacroDroid.

### 2. Téléverser le sketch

`arduino/plan_b_android/plan_b_android.ino`. Tu peux changer `APPEL_WIFI_PASSWORD` (8 caractères minimum).

### 3. Connecter l'Android

Wi-Fi **ColdChain**, mot de passe `frigo12345`. S'il affiche « pas d'accès à Internet », choisir **rester connecté**.

### 4. Tester

Moniteur série à 115200 bauds : taper `a` puis Entrée. Le téléphone doit sonner.

| Message du moniteur série | Cause |
|---|---|
| `code 200` et ça sonne | tout marche |
| `code 200` mais pas d'appel | autorisation d'appel, crédit ou réseau mobile de l'Android |
| `code 404` | l'identifiant MacroDroid n'est pas `appel` |
| `code -1` | macro désactivée, MacroDroid fermé ou port différent de 8080 |
| `aucun Android connecté` | l'Android a quitté le Wi-Fi ColdChain |

