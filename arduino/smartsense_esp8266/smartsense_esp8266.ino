/*
  SmartSense AI - ESP8266 + DHT11 : mesures par MQTT + appel telephonique sans Internet

  1) MESURES (Wi-Fi du partage iPhone)
     publie   sensors/esp8266-001/dht11       {"temp":21.8,"hum":49.0}
     publie   sensors/esp8266-001/appel       {"temp":30.2}   (appel demande, pour le journal)
     ecoute   devices/esp8266-001/cmd/config  {"interval_s":1200,"temp_min":2,"temp_max":25}
     L'intervalle et les seuils se changent dans /admin/ : pas besoin de televerser a nouveau.

  2) APPEL (marche meme sans Internet, sans PC et sans partage iPhone)
     La carte cree son propre Wi-Fi local "ColdChain". Un ancien Android avec une carte SIM
     s'y connecte. Si la temperature sort des seuils, la carte ouvre http://IP_ANDROID:8080/appel
     et l'application MacroDroid passe un appel normal par le reseau mobile.
     Un seul appel par incident. Explications : APPEL_TELEPHONE.md

  Moniteur serie (115200 bauds) : envoyer la lettre  a  = tester l'appel.

  Cablage : DHT11 DATA -> D1, VCC -> 3V3, GND -> GND
  Bibliotheques : "DHT sensor library" + "Adafruit Unified Sensor" + "PubSubClient" (Nick O'Leary)
  Carte : NodeMCU 1.0 (ESP-12E Module)

  A MODIFIER : WIFI_SSID, WIFI_PASSWORD, MQTT_HOST, MQTT_PASSWORD, APPEL_WIFI_PASSWORD.
*/

#include <ESP8266WiFi.h>
#include <ESP8266HTTPClient.h>
#include <EEPROM.h>
#include <PubSubClient.h>
#include <DHT.h>
extern "C" {
#include <user_interface.h>
}

// ---------------- A MODIFIER ----------------
const char* WIFI_SSID     = "Iphone D.D";
const char* WIFI_PASSWORD = "mdp";
const char* MQTT_HOST     = "172.20.10.6";   // IP du PC (commande ipconfig)
const char* MQTT_PASSWORD = "mdp";           // meme valeur que MQTT_PASSWORD dans .env

// Wi-Fi local cree par la carte pour l'ancien Android (8 caracteres minimum)
const char* APPEL_WIFI_SSID     = "ColdChain";
const char* APPEL_WIFI_PASSWORD = "frigo12345";
// --------------------------------------------

const int   APPEL_PORT   = 8080;      // port de MacroDroid
const char* APPEL_CHEMIN = "/appel";  // identifiant du declencheur MacroDroid

const int   MQTT_PORT    = 1883;
const char* MQTT_USER    = "esp8266";
const char* CLIENT_ID    = "esp8266-001";
const char* TOPIC_MESURE = "sensors/esp8266-001/dht11";
const char* TOPIC_APPEL  = "sensors/esp8266-001/appel";
const char* TOPIC_CONFIG = "devices/esp8266-001/cmd/config";

#define DHTPIN  D1
#define DHTTYPE DHT11
DHT dht(DHTPIN, DHTTYPE);

WiFiClient wifi;
PubSubClient mqtt(wifi);

// Reglages gardes en memoire : encore valables apres une coupure de courant sans Internet.
struct Reglages {
  uint32_t marque;
  uint32_t intervalleS;
  float tempMin;
  float tempMax;
};
const uint32_t MARQUE = 0x53534133;
const float SANS_SEUIL_BAS = -1000;
Reglages reglages = {MARQUE, 20 * 60, 2, 25};

unsigned long derniereMesure  = 0;
unsigned long dernierEssai    = 0;
unsigned long dernierWifi     = 0;
unsigned long dernierAppel    = 0;
bool mesureAFaire  = true;
bool mesureNonEnvoyee = false;
bool wifiAffiche   = false;
bool wifiEnEssai   = false;

bool  appelAFaire   = false;   // temperature hors seuils, appel pas encore passe
bool  incidentAppele = false;  // deja appele pour cet incident
bool  appelAJournaliser = false;
float tempAppel = 0;

// ------------------------------------------------------------------ reglages
bool lireNombre(const char* texte, const char* cle, float& valeur) {
  const char* p = strstr(texte, cle);
  if (!p) return false;
  p += strlen(cle);
  char* fin;
  float v = strtod(p, &fin);
  if (fin == p) return false;   // null ou texte
  valeur = v;
  return true;
}

// Message recu : {"interval_s": 1200, "temp_min": 2.0, "temp_max": 25.0}   (temp_min peut etre null)
void onConfig(char* topic, byte* payload, unsigned int length) {
  char texte[128];
  if (length >= sizeof(texte)) return;
  memcpy(texte, payload, length);
  texte[length] = '\0';

  Reglages r = reglages;
  float v;
  if (lireNombre(texte, "\"interval_s\":", v) && v >= 5 && v <= 86400) r.intervalleS = (uint32_t)v;
  if (lireNombre(texte, "\"temp_max\":", v)) {
    r.tempMax = v;
    r.tempMin = lireNombre(texte, "\"temp_min\":", v) ? v : SANS_SEUIL_BAS;
  }
  if (memcmp(&r, &reglages, sizeof(r)) != 0) {
    reglages = r;
    EEPROM.put(0, reglages);
    EEPROM.commit();
  }
  Serial.printf("Reglages : une mesure toutes les %lu s, seuils %.1f / %.1f C\n",
                (unsigned long)reglages.intervalleS, reglages.tempMin, reglages.tempMax);
}

// ------------------------------------------------------------------ appel telephonique
// Demande l'appel a chaque appareil connecte au Wi-Fi "ColdChain". true si MacroDroid a repondu.
bool demanderAppel() {
  bool ok = false, trouve = false;
  struct station_info* liste = wifi_softap_get_station_info();
  for (struct station_info* s = liste; s && !ok; s = STAILQ_NEXT(s, next)) {
    IPAddress ip(s->ip.addr);
    if (ip[0] == 0) continue;
    trouve = true;
    WiFiClient client;
    HTTPClient http;
    http.setTimeout(5000);
    String url = "http://" + ip.toString() + ":" + String(APPEL_PORT) + APPEL_CHEMIN;
    int code = http.begin(client, url) ? http.GET() : -100;
    http.end();
    Serial.printf("APPEL : %s -> code %d\n", url.c_str(), code);
    if (code == 404) Serial.println("404 : l'identifiant du declencheur MacroDroid doit etre \"appel\".");
    ok = code >= 200 && code < 300;
  }
  wifi_softap_free_station_info();
  if (!trouve) Serial.printf("APPEL impossible : aucun Android connecte au Wi-Fi %s.\n", APPEL_WIFI_SSID);
  return ok;
}

// Un seul appel par incident. Remis a zero quand la temperature redevient normale.
void verifierSeuils(float temp) {
  bool hors = temp > reglages.tempMax || temp < reglages.tempMin;
  if (!hors) {
    appelAFaire = incidentAppele = false;
  } else if (!incidentAppele && !appelAFaire) {
    appelAFaire = true;
    dernierAppel = millis() - 30000;   // premier essai tout de suite
  }
  if (hors) tempAppel = temp;
}

void gererAppel() {
  if (!appelAFaire || wifiEnEssai || millis() - dernierAppel < 30000) return;  // un essai toutes les 30 s
  dernierAppel = millis();
  if (demanderAppel()) {
    appelAFaire = false;
    incidentAppele = true;
    appelAJournaliser = true;
    Serial.println("Appel demande a l'Android.");
  }
}

void journaliserAppel() {
  if (!appelAJournaliser || !mqtt.connected()) return;
  String message = "{\"temp\":" + String(tempAppel, 1) + "}";
  if (mqtt.publish(TOPIC_APPEL, message.c_str())) appelAJournaliser = false;
}

// ------------------------------------------------------------------ connexions
void gererWifi() {
  if (WiFi.status() == WL_CONNECTED) {
    wifiEnEssai = false;
    if (!wifiAffiche) {
      wifiAffiche = true;
      Serial.print("Wi-Fi connecte, IP de la carte : ");
      Serial.println(WiFi.localIP());
    }
    return;
  }
  wifiAffiche = false;
  // Chercher le partage iPhone fait changer la radio de canal et perturbe le Wi-Fi "ColdChain" :
  // on essaie 15 s par minute, et l'appel se fait entre deux essais (voir gererAppel).
  if (wifiEnEssai && millis() - dernierWifi > 15000) {
    WiFi.disconnect(false);
    wifiEnEssai = false;
    dernierWifi = millis();
    Serial.println("Partage iPhone introuvable : la surveillance et l'appel continuent sans lui.");
  } else if (!wifiEnEssai && (dernierWifi == 0 || millis() - dernierWifi > 45000)) {
    Serial.printf("Connexion au Wi-Fi %s...\n", WIFI_SSID);
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
    wifiEnEssai = true;
    dernierWifi = millis();
  }
}

void gererMqtt() {
  if (WiFi.status() != WL_CONNECTED) return;
  if (mqtt.connected()) { mqtt.loop(); return; }
  if (dernierEssai != 0 && millis() - dernierEssai < 10000) return;
  Serial.printf("Connexion MQTT a %s... ", MQTT_HOST);
  if (mqtt.connect(CLIENT_ID, MQTT_USER, MQTT_PASSWORD)) {
    Serial.println("OK");
    mqtt.subscribe(TOPIC_CONFIG, 1);
    if (mesureNonEnvoyee) mesureAFaire = true;   // le serveur n'a pas eu la derniere mesure
  } else {
    // -2 : broker injoignable (IP, pare-feu, Docker arrete) ; 5 : mauvais MQTT_PASSWORD
    Serial.printf("echec, code %d\n", mqtt.state());
  }
  dernierEssai = millis();
}

// ------------------------------------------------------------------ mesure
bool mesurer() {
  float hum  = dht.readHumidity();
  float temp = dht.readTemperature();
  if (isnan(hum) || isnan(temp)) {
    Serial.println("Lecture DHT11 impossible : verifier le cablage (DATA sur D1).");
    return false;
  }
  String message = "{\"temp\":" + String(temp, 1) + ",\"hum\":" + String(hum, 1) + "}";
  bool envoye = mqtt.connected() && mqtt.publish(TOPIC_MESURE, message.c_str());
  mesureNonEnvoyee = !envoye;
  Serial.printf("%s  %s  -> %s\n", TOPIC_MESURE, message.c_str(), envoye ? "envoye" : "serveur injoignable");
  verifierSeuils(temp);
  if (envoye) {                         // petit flash = mesure envoyee
    digitalWrite(LED_BUILTIN, LOW);
    delay(100);
    digitalWrite(LED_BUILTIN, HIGH);
  }
  return true;
}

void setup() {
  Serial.begin(115200);
  delay(200);
  pinMode(LED_BUILTIN, OUTPUT);
  digitalWrite(LED_BUILTIN, HIGH);  // LED eteinte (logique inversee sur l'ESP8266)
  dht.begin();

  EEPROM.begin(sizeof(Reglages));
  Reglages lus;
  EEPROM.get(0, lus);
  if (lus.marque == MARQUE) reglages = lus;

  WiFi.persistent(false);
  WiFi.setAutoReconnect(false);         // gere par gererWifi()
  WiFi.mode(WIFI_AP_STA);
  bool ap = WiFi.softAP(APPEL_WIFI_SSID, APPEL_WIFI_PASSWORD);
  Serial.printf("\nWi-Fi local %s : %s\n", APPEL_WIFI_SSID,
                ap ? "OK, connecter l'ancien Android dessus" : "ECHEC (mot de passe : 8 caracteres minimum)");

  wifi.setTimeout(3000);
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setCallback(onConfig);
  mqtt.setKeepAlive(60);
  mqtt.setSocketTimeout(5);
  delay(2000);  // le DHT11 a besoin de 2 s apres la mise sous tension
}

void loop() {
  gererWifi();
  gererMqtt();

  // La mesure et l'appel ne dependent ni du Wi-Fi ni du serveur.
  if (mesureAFaire || millis() - derniereMesure >= reglages.intervalleS * 1000UL) {
    if (mesurer()) {
      mesureAFaire = false;
      derniereMesure = millis();
    } else {
      delay(2000);  // nouvel essai tout de suite, sans attendre l'intervalle
    }
  }
  gererAppel();
  journaliserAppel();

  if (Serial.available() && Serial.read() == 'a') {
    Serial.println("Test de l'appel...");
    demanderAppel();
  }
  delay(10);
}

