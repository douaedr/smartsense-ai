/*
  SmartSense AI - ESP8266 + DHT11 + SIM900A : mesures par MQTT + appel telephonique sans Internet

  1) MESURES (Wi-Fi du partage iPhone)
     publie   sensors/esp8266-001/dht11       {"temp":21.8,"hum":49.0}
     publie   sensors/esp8266-001/appel       {"temp":30.2}   (le telephone a sonne, pour le journal)
     ecoute   devices/esp8266-001/cmd/config  {"interval_s":1200,"temp_min":2,"temp_max":25}

     PC injoignable : envoie la mesure directement au site public (HTTPS)

  2) APPEL (marche sans Internet, sans PC et sans partage iPhone)
     Si la temperature sort des seuils, le module GSM SIM900A appelle NUMERO_APPEL par le reseau 2G.
     Un seul appel par incident. Si le telephone n'a pas sonne, nouvel essai 30 s apres.

  Moniteur serie (115200 bauds) :  a = tester l'appel   g = diagnostic du module GSM

  Cablage DHT11   : DATA -> D1, VCC -> 3V3, GND -> GND
  Cablage SIM900A : 3VT -> D6, 3VR -> D5, GND -> GND
                    VCC5 et GND du connecteur blanc -> alimentation 5 V 2 A separee (jamais le 3V3)
  Bibliotheques : "DHT sensor library" + "Adafruit Unified Sensor" + "PubSubClient" (Nick O'Leary)
  Carte : NodeMCU 1.0 (ESP-12E Module)

  A MODIFIER : WIFI_SSID, WIFI_PASSWORD, MQTT_HOST, MQTT_PASSWORD, NUMERO_APPEL, SITE_CLE.
*/

#include <ESP8266WiFi.h>
#include <ESP8266HTTPClient.h>
#include <WiFiClientSecure.h>
#include <EEPROM.h>
#include <SoftwareSerial.h>
#include <PubSubClient.h>
#include <DHT.h>
// ---------------- A MODIFIER ----------------
const char* WIFI_SSID     = "Iphone D.D";
const char* WIFI_PASSWORD = "mdp";
const char* MQTT_HOST     = "172.20.10.6";   // IP du PC (commande ipconfig)
const char* MQTT_PASSWORD = "mdp";           // meme valeur que MQTT_PASSWORD dans .env

// Telephone a appeler, au format international. La carte SIM du module doit etre differente.
const char* NUMERO_APPEL  = "+212XXXXXXXXX";

// Site public. SITE_CLE = DEVICE_API_KEY de ce site ; vide = pas d'envoi.
const char* SITE_URL      = "https://douaedr.pythonanywhere.com/post/";
const char* SITE_CLE      = "";
// --------------------------------------------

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

SoftwareSerial gsm(D6, D5);   // RX = D6 (vers 3VT), TX = D5 (vers 3VR)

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
bool siteAFaire    = false;    // derniere mesure pas encore envoyee au site public
String messageSite;
bool wifiAffiche   = false;
bool wifiEnEssai   = false;

bool  appelEnCours  = false;   // le module est en train d'appeler
bool  appelDeTest   = false;   // lance avec la lettre a
bool  aSonne        = false;
unsigned long debutAppel = 0, dernierSuivi = 0, decrocheA = 0;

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

// ------------------------------------------------------------------ module GSM
// Envoie une commande et attend OK ou une erreur. Renvoie tout le texte recu.
String gsmCommande(const char* commande, unsigned long attente = 2000) {
  while (gsm.available()) gsm.read();
  gsm.print(commande);
  gsm.print("\r");
  String r;
  unsigned long debut = millis();
  while (millis() - debut < attente) {
    while (gsm.available() && r.length() < 400) r += (char)gsm.read();
    if (r.indexOf("OK\r") >= 0 || r.indexOf("ERROR") >= 0 || r.indexOf("NO CARRIER") >= 0 ||
        r.indexOf("NO DIAL") >= 0 || r.indexOf("BUSY") >= 0) break;
    delay(5);
  }
  return r;
}

// Le module repond-il ? Cherche aussi sa vitesse (9600 en general).
bool gsmRepond() {
  static const long VITESSES[] = {9600, 115200, 19200};
  for (int i = 0; i < 2; i++)
    if (gsmCommande("AT", 400).indexOf("OK") >= 0) { gsmCommande("ATE0", 500); return true; }
  for (long v : VITESSES) {
    gsm.begin(v);
    for (int i = 0; i < 3; i++) {
      if (gsmCommande("AT", 400).indexOf("OK") < 0) continue;
      if (v != 9600) { gsmCommande("AT+IPR=9600", 500); gsm.begin(9600); delay(100); }
      gsmCommande("ATE0", 500);
      return true;
    }
  }
  gsm.begin(9600);
  return false;
}

bool gsmSimPrete() { return gsmCommande("AT+CPIN?", 5000).indexOf("READY") >= 0; }

// 1 ou 5 = connecte, 2 = recherche, 3 = refuse, 0 = ne cherche pas, -1 = pas de reponse
int gsmReseau() {
  String r = gsmCommande("AT+CREG?");
  int p = r.indexOf("+CREG:");
  p = p < 0 ? -1 : r.indexOf(',', p);
  return p < 0 ? -1 : r.substring(p + 1).toInt();
}

bool gsmPret() {
  if (!gsmRepond()) {
    Serial.println("GSM : pas de reponse. Verifier le 5 V, le GND commun, 3VT -> D6 et 3VR -> D5.");
    return false;
  }
  if (!gsmSimPrete()) {
    Serial.println("GSM : carte SIM absente, mal inseree ou code PIN encore actif.");
    return false;
  }
  int n = gsmReseau();
  if (n == 1 || n == 5) return true;
  Serial.printf("GSM : pas encore connecte au reseau 2G (etat %d).\n", n);
  return false;
}

void gsmDiagnostic() {
  Serial.println("--- Diagnostic GSM ---");
  if (!gsmRepond()) { gsmPret(); return; }
  const char* COMMANDES[] = {"AT+CGMR", "AT+CPIN?", "AT+CSQ", "AT+CREG?", "AT+COPS?"};
  for (const char* c : COMMANDES) {
    String r = gsmCommande(c, 5000);
    r.replace("\r", "");
    r.replace("\n", " ");
    r.trim();
    Serial.printf("%-9s %s\n", c, r.c_str());
  }
  int n = gsmReseau();
  Serial.println(n == 1 || n == 5 ? "RESEAU OK : taper a pour tester l'appel."
               : n == 3 ? "RESEAU REFUSE : SIM, operateur ou module bloque pour cette region."
                        : "PAS DE RESEAU : verifier l'antenne et la 2G, attendre 1 min, retaper g.");
}

// ------------------------------------------------------------------ appel telephonique
bool demarrerAppel(bool test) {
  if (!gsmPret()) return false;
  String r = gsmCommande(("ATD" + String(NUMERO_APPEL) + ";").c_str(), 8000);
  if (r.indexOf("OK") < 0) {
    r.trim();
    Serial.printf("APPEL refuse par le module : %s\n", r.c_str());
    return false;
  }
  Serial.println("APPEL : numerotation...");
  appelEnCours = true;
  appelDeTest = test;
  aSonne = false;
  decrocheA = 0;
  debutAppel = dernierSuivi = millis();
  return true;
}

void finirAppel() {
  appelEnCours = false;
  dernierAppel = millis();   // l'attente de 30 s part de la fin de l'appel
  Serial.println(aSonne ? "APPEL termine : le telephone a sonne." : "APPEL echoue : le telephone n'a pas sonne.");
  if (aSonne && !appelDeTest) {
    appelAFaire = false;
    incidentAppele = true;
    appelAJournaliser = true;
  }
}

// Suit l'appel sans bloquer les mesures : sonnerie, decroche, fin. 40 s au maximum.
void suivreAppel() {
  if (!appelEnCours || millis() - dernierSuivi < 2000) return;
  dernierSuivi = millis();
  String r = gsmCommande("AT+CLCC");
  int p = r.indexOf("+CLCC: 1,0,");
  if (p >= 0) {
    int etat = r.substring(p + 11).toInt();     // 0 decroche, 2 numerotation, 3 sonnerie
    if (etat == 3 && !aSonne) { aSonne = true; Serial.println("APPEL : ca sonne."); }
    if (etat == 0 && !decrocheA) { aSonne = true; decrocheA = millis(); Serial.println("APPEL : decroche."); }
  }
  bool fini = p < 0 && r.indexOf("OK") >= 0;    // plus aucun appel : refuse ou raccroche
  if (fini || millis() - debutAppel > 40000 || (decrocheA && millis() - decrocheA > 8000)) {
    if (!fini) gsmCommande("ATH");
    finirAppel();
  }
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
  suivreAppel();
  if (!appelAFaire || appelEnCours || millis() - dernierAppel < 30000) return;  // un essai toutes les 30 s
  dernierAppel = millis();
  demarrerAppel(false);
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
  if (wifiEnEssai && millis() - dernierWifi > 30000) {
    WiFi.disconnect(false);
    wifiEnEssai = false;
    dernierWifi = millis();
    Serial.println("Partage iPhone introuvable : la surveillance et l'appel continuent sans lui.");
  } else if (!wifiEnEssai && (dernierWifi == 0 || millis() - dernierWifi > 5000)) {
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

// ------------------------------------------------------------------ site public
// Affiche a quelle etape la connexion echoue : adresse, connexion ou chiffrement.
void diagnosticSite(BearSSL::WiFiClientSecure& client) {
  char texte[80] = "";
  int ssl = client.getLastSSLError(texte, sizeof(texte));
  IPAddress ip;
  bool dns = WiFi.hostByName("douaedr.pythonanywhere.com", ip, 8000);
  bool tcp = false;
  if (dns) {
    WiFiClient essai;
    essai.setTimeout(8000);
    tcp = essai.connect(ip, 443);
    essai.stop();
  }
  Serial.printf("  adresse %s (%s), connexion %s, chiffrement %d %s, DNS %s, memoire %u / bloc %u\n",
                dns ? "OK" : "ECHEC", ip.toString().c_str(), tcp ? "OK" : "ECHEC", ssl, texte,
                WiFi.dnsIP().toString().c_str(), ESP.getFreeHeap(), ESP.getMaxFreeBlockSize());
}

// Connexion chiffree, mais le certificat du site n'est pas verifie (setInsecure).
void envoyerSite() {
  if (!siteAFaire || appelEnCours || WiFi.status() != WL_CONNECTED) return;
  siteAFaire = false;
  if (!SITE_CLE[0]) return;
  BearSSL::WiFiClientSecure client;
  client.setInsecure();
  HTTPClient http;
  http.setTimeout(20000);   // la connexion chiffree peut etre lente sur un partage de telephone
  int code = -100;
  if (http.begin(client, SITE_URL)) {
    http.addHeader("Content-Type", "application/json");
    http.addHeader("X-API-KEY", SITE_CLE);
    code = http.POST(messageSite);
    http.end();
  }
  // 201 : enregistree ; 403 : mauvaise SITE_CLE ; negatif : pas de connexion Internet
  Serial.printf("Site public : code %d%s\n", code, code == 201 ? " (OK)" : "");
  if (code < 0) diagnosticSite(client);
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
  messageSite = message;
  siteAFaire = !envoye;   // PC joignable : c'est lui qui copie la mesure sur le site (MIROIR_URL)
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
  WiFi.mode(WIFI_STA);
  gsm.begin(9600);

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
  envoyerSite();   // apres l'appel : un site lent ne le retarde pas

  if (Serial.available()) {
    char c = Serial.read();
    if (c == 'a' && !appelEnCours) { Serial.println("Test de l'appel..."); demarrerAppel(true); }
    if (c == 'g' && !appelEnCours) gsmDiagnostic();
  }
  delay(10);
}

