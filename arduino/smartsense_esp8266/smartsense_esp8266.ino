/*
  SmartSense AI - ESP8266 + DHT11 -> API Django (POST /post/)

  Cablage : DHT11 DATA -> D1, VCC -> 3V3, GND -> GND
  Bibliotheques (Arduino IDE > Gestionnaire de bibliotheques) :
    - "DHT sensor library" (Adafruit) + "Adafruit Unified Sensor"
  Carte : NodeMCU 1.0 (ESP-12E Module), via le gestionnaire de cartes ESP8266.

  A MODIFIER avant de televerser : WIFI_SSID, WIFI_PASSWORD, SERVER_URL, DEVICE_API_KEY.
*/

#include <ESP8266WiFi.h>
#include <ESP8266HTTPClient.h>
#include <WiFiClient.h>
#include <WiFiClientSecureBearSSL.h>
#include <DHT.h>

// ---------------- A MODIFIER ----------------
const char* WIFI_SSID     = "Iphone D.D";
const char* WIFI_PASSWORD = "mdp";

// Serveur local (PC)   : "http://172.20.10.6:8000/post/"   (IP du PC : commande ipconfig)
// Serveur en ligne     : "https://VOTRE_IDENTIFIANT.pythonanywhere.com/post/"
const char* SERVER_URL = "http://172.20.10.6:8000/post/";

// Meme valeur que DEVICE_API_KEY dans le .env du serveur ("" si vide cote serveur)
const char* DEVICE_API_KEY = "";

// Une mesure toutes les 10 s (demo). Mettre 60000 (1 min) pour collecter des donnees d'entrainement.
const unsigned long INTERVAL_MS = 10000;
// --------------------------------------------

#define DHTPIN  D1
#define DHTTYPE DHT11
DHT dht(DHTPIN, DHTTYPE);

unsigned long lastSend = 0;

void connectWifi() {
  if (WiFi.status() == WL_CONNECTED) return;
  Serial.printf("Connexion au Wi-Fi %s", WIFI_SSID);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  unsigned long start = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - start < 20000) {
    delay(500);
    Serial.print(".");
  }
  if (WiFi.status() == WL_CONNECTED) {
    Serial.print("\nConnecte, IP de l'ESP : ");
    Serial.println(WiFi.localIP());
  } else {
    Serial.println("\nEchec Wi-Fi, nouvel essai au prochain cycle.");
  }
}

int postMeasure(float temp, float hum) {
  String body = "{\"temp\":" + String(temp, 1) + ",\"hum\":" + String(hum, 1) + "}";
  String url = SERVER_URL;
  HTTPClient http;
  http.setTimeout(30000);  // le serveur envoie les alertes avant de repondre
  int code;

  if (url.startsWith("https")) {
    // HTTPS (PythonAnywhere) : on ne verifie pas le certificat (suffisant pour un projet de cours).
    std::unique_ptr<BearSSL::WiFiClientSecure> client(new BearSSL::WiFiClientSecure);
    client->setInsecure();
    if (!http.begin(*client, url)) return -100;
    http.addHeader("Content-Type", "application/json");
    if (strlen(DEVICE_API_KEY) > 0) http.addHeader("X-API-KEY", DEVICE_API_KEY);
    code = http.POST(body);
    http.end();
  } else {
    WiFiClient client;
    if (!http.begin(client, url)) return -100;
    http.addHeader("Content-Type", "application/json");
    if (strlen(DEVICE_API_KEY) > 0) http.addHeader("X-API-KEY", DEVICE_API_KEY);
    code = http.POST(body);
    http.end();
  }

  Serial.printf("POST %s  temp=%.1f  hum=%.1f  -> code HTTP %d\n", SERVER_URL, temp, hum, code);
  return code;
}

void setup() {
  Serial.begin(115200);
  delay(200);
  pinMode(LED_BUILTIN, OUTPUT);
  digitalWrite(LED_BUILTIN, HIGH);  // LED eteinte (logique inversee sur l'ESP8266)
  dht.begin();
  connectWifi();
}

void loop() {
  if (millis() - lastSend < INTERVAL_MS && lastSend != 0) return;
  lastSend = millis();

  connectWifi();
  if (WiFi.status() != WL_CONNECTED) return;

  float hum = dht.readHumidity();
  float temp = dht.readTemperature();
  if (isnan(hum) || isnan(temp)) {
    Serial.println("Lecture DHT11 impossible : verifier le cablage (DATA sur D1).");
    return;
  }

  int code = postMeasure(temp, hum);
  if (code == 201) {
    digitalWrite(LED_BUILTIN, LOW);   // petit flash = mesure acceptee
    delay(100);
    digitalWrite(LED_BUILTIN, HIGH);
  } else if (code == 403) {
    Serial.println("403 : DEVICE_API_KEY differente entre l'ESP et le .env du serveur.");
  } else if (code < 0) {
    Serial.println("Serveur injoignable : verifier SERVER_URL, le pare-feu et que le serveur tourne.");
  }
}
