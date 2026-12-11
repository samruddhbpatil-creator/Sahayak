#pragma once
// SahAyak wearable: MPU6050 (50 Hz) + MAX30102 + anchor RSSI + SOS -> one MQTT (verified TLS) batch every three seconds.
// Original sensor ranges, scaling, calibration and SparkFun beat detection are retained.
// FIFO timing, signal freshness, and missing sensor handling have been revised. Libraries: PubSubClient, "SparkFun MAX3010x". Core: esp32 3.x.
//
// CPU layout:  core 1 = sampler task (sensors only, 50 Hz) + loop() (SOS, status).
//              core 0 = Wi-Fi stack + net task (TLS, MQTT, JSON). TLS/JSON runs separately from sampling; timing still requires hardware verification.
// The net task sleeps until a batch is ready (task notification) instead of polling.
#include <Arduino.h>
#include <atomic>
#include <esp_system.h>
#include <Wire.h>
#include <WiFi.h>
#include <esp_wifi.h>
#include <esp_now.h>
#include <WiFiClientSecure.h>
#include <PubSubClient.h>
#include <time.h>

// ============================================================
// 1) SETTINGS: EDIT THIS SECTION (Wi-Fi hotspot, EMQX, SOS pin)
// ============================================================
// ===================== SahAyak wearable configuration =====================
// Edit only this settings block. Sensor settings below are copied unchanged from your sketches.

// ---- PIN ASSIGNMENT (defaults are the pins from your working sketches) ----
// MPU6050 and MAX30102 share ONE I2C bus (different addresses: 0x68 and 0x57), so they use the same two pins:
//   MPU6050  : VCC->3V3  GND->GND  SDA->I2C_SDA_PIN  SCL->I2C_SCL_PIN  AD0->GND
//   MAX30102 : VIN->3V3  GND->GND  SDA->I2C_SDA_PIN  SCL->I2C_SCL_PIN  (INT pin not used)
//   SOS button: one leg to SOS_PIN, other leg to GND (internal pull-up used)
#define I2C_SDA_PIN        21
#define I2C_SCL_PIN        22
#define SOS_PIN            4                // -1 = no button (use serial test: type s / c)

// ---- Wi-Fi: your phone's mobile hotspot (must be 2.4 GHz) ----
// iPhone: Settings > Personal Hotspot > turn ON "Maximize Compatibility". Android: set the hotspot band to 2.4 GHz.
#if __has_include("secrets.h")
#include "secrets.h"
#else
#include "secrets.example.h"
#endif
#define WIFI_RETRY_MS    10000

// MQTT uses a verified server certificate and the hostname in secrets.h.
#define MQTT_PORT        8883
#define MQTT_BUF_BYTES   16384               // 150 rows plus MQTT framing
#define MQTT_KEEPALIVE_S 30
#define MQTT_RETRY_MIN_MS 3000              // reconnect backoff: starts here, doubles on each failure
#define MQTT_RETRY_MAX_MS 30000             // ...up to this (a TLS handshake is expensive, so don't hammer)
#define DEVICE_ID        "band-01"
#define MQTT_TOPIC       "sahayak/band-01/raw"

// ---- IMU stream (fixed by the fall model: 50 Hz, 2 s window) ----
#define SAMPLE_RATE_HZ   50
#define BATCH_SECONDS    3                  // 150 rows per full batch

// ---- Geofence anchor (ESP-NOW beacons) ----
#define ANCHOR_ID          "anchor-01"      // must match anchor/anchor.ino
#define BEACON_MAGIC       0x53414831UL     // must match anchor/anchor.ino
#define BEACON_TIMEOUT_MS  10000            // no beacon for this long -> anchor_id/rssi = null (slow updates are fine)
#define RSSI_ALPHA         0.25f            // EMA factor (same as your tag sketch)
// Serial-monitor label only (NOT sent over MQTT; the backend decides the real geofence). Same values as your tag sketch.
#define GEO_ENTER_RSSI     -66              // at or above this -> INSIDE
#define GEO_EXIT_RSSI      -73              // below this (once inside) -> OUTSIDE

// ---- SOS ----
#define SOS_DEBOUNCE_MS    40
#define SOS_CLEAR_HOLD_MS  3000             // press-and-hold while latched to clear

// ---- Power / CPU ----
#define CPU_MHZ            160              // Fixed clock for prototype responsiveness.
#define WIFI_PS_MODE       WIFI_PS_NONE     // use WIFI_PS_NONE if the status line shows few beacons
// #define WIFI_TX_POWER   WIFI_POWER_15dBm      // optional: lower Wi-Fi TX power (phone is close). Untested.

// ---- Serial Monitor output (115200 baud) ----
#define SERIAL_PRINT_GEO   1
#define GEO_PRINT_SEC      5
#define SERIAL_STATUS_SEC  10

#define NETWORK_ENABLED    1                // 0 = sensors + Serial only (no Wi-Fi / MQTT / ESP-NOW). For isolating PPG problems.

// ============================================================
// 2) JSON BUILDER (do not edit)
// ============================================================
#include "telemetry_json.h"

// ============================================================
// 3) MAIN CODE (do not edit)
// ============================================================
#include "MAX30105.h"
#include "heartRate.h"

static SemaphoreHandle_t i2cMtx;

// ---------------- MPU6050 (unchanged) ----------------
const uint8_t MPU = 0x68;
const float ACC_LSB = 4096.0;              // +/-8 g
const float GYR_LSB = 32.8;                // +/-1000 deg/s
float gOff[3] = {0, 0, 0};
bool imuOk = false;

void writeReg(uint8_t r, uint8_t v) { Wire.beginTransmission(MPU); Wire.write(r); Wire.write(v); Wire.endTransmission(); }

bool readRaw(int16_t *d) {                 // d[0..2]=acc, d[3]=temp, d[4..6]=gyro
  Wire.beginTransmission(MPU); Wire.write(0x3B);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom((int)MPU, 14) != 14) return false;
  for (int i = 0; i < 7; i++) { int16_t hi = Wire.read(); d[i] = (hi << 8) | Wire.read(); }
  return true;
}

// MAX30102: original SparkFun beat detection and four-beat average.
MAX30105 particleSensor;
bool ppgOk = false;
static portMUX_TYPE ppgMux = portMUX_INITIALIZER_UNLOCKED;
struct PpgSnapshot { uint32_t sampledAt; uint32_t beatAt; long ir; long red; int bpm; bool contact; };
static PpgSnapshot ppgSnapshot = {};
const long FINGER_THRESHOLD = 50000;
static void ppgTask(void *) {
  uint32_t lastBeat=0, validBeat=0; uint8_t rates[4]={}; unsigned rateSpot=0; int avg=0; bool contact=false;
  for (;;) {
    xSemaphoreTake(i2cMtx, portMAX_DELAY);
    particleSensor.check();
    xSemaphoreGive(i2cMtx);
    unsigned count=particleSensor.available();
    uint32_t now=millis();
    while (particleSensor.available()) {
      long ir=particleSensor.getFIFOIR(), red=particleSensor.getFIFORed();
      // 100 sensor samples/s averaged in groups of 4 => 25 FIFO readings/s.
      uint32_t sampleAt=now-40U*(count>0?count-1:0); if(count) --count;
      bool nextContact=ir>FINGER_THRESHOLD;
      if (nextContact != contact) { contact=nextContact; lastBeat=0; validBeat=0; avg=0; rateSpot=0; memset(rates,0,sizeof rates); }
      if (contact && checkForBeat(ir)) {
        if (lastBeat) {
          uint32_t dt=sampleAt-lastBeat;
          if(dt) {
            float candidate=60000.0f/dt;
            if (candidate>=40 && candidate<=200) {
              rates[rateSpot++%4]=(uint8_t)lroundf(candidate);
              unsigned sum=0,n=0; for(uint8_t r:rates) if(r){sum+=r; ++n;}
              avg=n?sum/n:0; validBeat=sampleAt;
            }
          }
        }
        lastBeat=sampleAt;
      }
      portENTER_CRITICAL(&ppgMux);
      ppgSnapshot={sampleAt,validBeat,ir,red,avg,contact};
      portEXIT_CRITICAL(&ppgMux);
      particleSensor.nextSample();
    }
    vTaskDelay(pdMS_TO_TICKS(2));
  }
}

// ---------------- Anchor beacons over ESP-NOW ----------------
typedef struct __attribute__((packed)) { uint32_t magic; uint32_t seq; char id[12]; } AnchorBeacon;

static portMUX_TYPE geoMux = portMUX_INITIALIZER_UNLOCKED;
static float emaRssi = -100.0f;
static bool hasEma = false;
static uint32_t lastRxMs = 0;
static std::atomic<uint32_t> beaconCount{0};

void onDataRecv(const esp_now_recv_info_t *info, const uint8_t *data, int len) {
  if (!info || !info->rx_ctrl || len < (int)sizeof(AnchorBeacon)) return;
  AnchorBeacon b; memcpy(&b, data, sizeof(b));
  if (b.magic != BEACON_MAGIC) return;
  b.id[sizeof(b.id) - 1] = 0;
  if (strcmp(b.id, ANCHOR_ID) != 0) return;
  int rssi = info->rx_ctrl->rssi;
  uint32_t now = millis();
  portENTER_CRITICAL(&geoMux);
  if (!hasEma || (int32_t)(now - lastRxMs) > (int32_t)BEACON_TIMEOUT_MS) { emaRssi = rssi; hasEma = true; }
  else emaRssi = RSSI_ALPHA * rssi + (1.0f - RSSI_ALPHA) * emaRssi;
  lastRxMs = now; beaconCount++;
  portEXIT_CRITICAL(&geoMux);
}

static bool readAnchor(int &rssi) {          // false = anchor not heard recently -> report unknown
  uint32_t now = millis(); bool ok = false;
  portENTER_CRITICAL(&geoMux);
  if (hasEma && (int32_t)(now - lastRxMs) <= (int32_t)BEACON_TIMEOUT_MS) { rssi = (int)lroundf(emaRssi); ok = true; }
  portEXIT_CRITICAL(&geoMux);
  return ok;
}

// ---------------- Batching ----------------
#define RING 4
static Batch ring[RING];
static Batch cur;                            // being filled by the sampler task
static Batch pubBatch;                       // being published by loop()
static int ringHead = 0, ringTail = 0, ringCount = 0;
static SemaphoreHandle_t ringMtx;
static uint32_t seqCounter=0;
static std::atomic<uint32_t> droppedBatches{0}, imuFails{0};
static std::atomic<bool> sosLatched{false};
static uint32_t bootId=0;
static std::atomic<TaskHandle_t> netTaskHandle{nullptr};
static std::atomic<bool> wifiUp{false}, mqttUp{false};

static void finishBatch() {
  cur.seq = seqCounter++;
  cur.boot=bootId; cur.queuedAt=millis();
  time_t nowT = time(nullptr);
  cur.ts = (nowT > 1700000000) ? (uint32_t)nowT : 0;
  PpgSnapshot p;
  portENTER_CRITICAL(&ppgMux); p=ppgSnapshot; portEXIT_CRITICAL(&ppgMux);
  uint32_t now=millis();
  bool ppgFresh=ppgOk && p.contact && (now-p.sampledAt)<1000;
  cur.irValid=ppgFresh; cur.ir=p.ir; cur.red=p.red;
  cur.bpm=ppgFresh && p.beatAt && (now-p.beatAt)<3500 ? p.bpm : 0;
  int r=0; cur.rssiValid=readAnchor(r); cur.rssi=r;
  cur.sos=sosLatched.load();
  xSemaphoreTake(ringMtx, portMAX_DELAY);
  if (ringCount == RING) { ringTail = (ringTail + 1) % RING; ringCount--; droppedBatches++; }
  ring[ringHead] = cur; ringHead = (ringHead + 1) % RING; ringCount++;
  xSemaphoreGive(ringMtx);
  cur.n = 0;
  if (auto task=netTaskHandle.load()) xTaskNotifyGive(task);   // wake the net task: a batch is ready
}

static bool popBatch(Batch &out) {
  bool ok = false;
  xSemaphoreTake(ringMtx, portMAX_DELAY);
  if (ringCount > 0) { out = ring[ringTail]; ringTail = (ringTail + 1) % RING; ringCount--; ok = true; }
  xSemaphoreGive(ringMtx);
  return ok;
}

static void samplerTask(void *) {
  TickType_t last = xTaskGetTickCount();
  uint16_t ticks = 0;
  for (;;) {
    vTaskDelayUntil(&last, pdMS_TO_TICKS(1000 / SAMPLE_RATE_HZ));   // 20 ms = 50 Hz
    if (imuOk) {
      int16_t d[7];
      xSemaphoreTake(i2cMtx, portMAX_DELAY);
      uint32_t t=millis();
      bool okRead = readRaw(d);
      xSemaphoreGive(i2cMtx);
      if (okRead) {
        if (cur.n < BATCH_N) {
          Row &r = cur.rows[cur.n++];
          r.t = t;
          r.v[0] = d[0] / ACC_LSB; r.v[1] = d[1] / ACC_LSB; r.v[2] = d[2] / ACC_LSB;
          r.v[3] = (d[4] - gOff[0]) / GYR_LSB; r.v[4] = (d[5] - gOff[1]) / GYR_LSB; r.v[5] = (d[6] - gOff[2]) / GYR_LSB;
          // Raw samples are included in MQTT; avoid serial output in the sampler.
        }
      } else imuFails++;                     // dropped, never faked
    }
    if (++ticks >= BATCH_N) { ticks = 0; finishBatch(); }
  }
}

// ---------------- Network (runs only in netTask on core 0) ----------------
WiFiClientSecure tlsClient;
PubSubClient mqtt(tlsClient);
static char jsonBuf[MQTT_BUF_BYTES - 64];
static uint32_t lastWifiTry = 0, lastMqttTry = 0, wifiUpAt = 0, mqttRetryMs = MQTT_RETRY_MIN_MS;
static std::atomic<uint32_t> published{0}, pubFail{0}, oversize{0};

static void maintainNetwork(uint32_t now) {
  static bool wasUp = false;
  bool up = WiFi.status() == WL_CONNECTED;
  if (up && !wasUp) {
    wifiUpAt = now;
    esp_wifi_set_ps(WIFI_PS_MODE);
    Serial.printf("# Wi-Fi up, IP %s, channel %d (anchor burst must include this channel)\n",
                  WiFi.localIP().toString().c_str(), WiFi.channel());
  }
  if (!up && wasUp) Serial.println("# Wi-Fi lost, retrying");
  wasUp = up; wifiUp = up;
  if (!up) {
    mqttUp = false;
    if (now - lastWifiTry > WIFI_RETRY_MS) { lastWifiTry = now; WiFi.disconnect(); WiFi.begin(WIFI_SSID, WIFI_PASS); }
    return;
  }
  if (!mqtt.connected() && time(nullptr)>1700000000 && now - lastMqttTry > mqttRetryMs) {
    lastMqttTry = now;
    Serial.println("# MQTT/TLS connecting (a few seconds at configured CPU frequency; sampling is unaffected)...");
    bool ok = mqtt.connect(DEVICE_ID, MQTT_USER, MQTT_PASS);
    if (ok) { mqttRetryMs = MQTT_RETRY_MIN_MS; Serial.println("# MQTT connected"); }
    else {
      char err[100] = "";
      tlsClient.lastError(err, sizeof(err));
      Serial.printf("# MQTT connect failed: mqtt state %d, tls: %s (retry in %lu ms)\n", mqtt.state(), err, (unsigned long)mqttRetryMs);
      mqttRetryMs = mqttRetryMs * 2 < MQTT_RETRY_MAX_MS ? mqttRetryMs * 2 : MQTT_RETRY_MAX_MS;
    }
  }
  mqttUp = mqtt.connected();
}

static void netTask(void *) {
  for (;;) {
    ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(250));        // sleeps until a batch is ready (or 250 ms for keep-alive)
    maintainNetwork(millis());
    if (mqtt.connected()) mqtt.loop();
    while (mqtt.connected() && popBatch(pubBatch)) {
      if (millis()-pubBatch.queuedAt>9000 || !pubBatch.ts) { droppedBatches++; continue; }
      int len = buildJson(pubBatch, jsonBuf, sizeof(jsonBuf));
      if (len < 0) { oversize++; continue; }
      if (mqtt.publish(MQTT_TOPIC, (const uint8_t *)jsonBuf, (unsigned int)len)) { published++; Serial.printf("# published seq=%lu rows=%u bpm=%d rssi=%d SOS=%d\n",(unsigned long)pubBatch.seq,pubBatch.n,pubBatch.bpm,pubBatch.rssi,pubBatch.sos); } else pubFail++;
    }
    mqttUp = mqtt.connected();
  }
}

// ---------------- SOS ----------------
static void sosPoll(uint32_t now) {
#if SOS_PIN >= 0
  static bool lastRaw = false, pressed = false, holdArmed = false;
  static uint32_t lastChange = 0, pressStart = 0;
  bool raw = digitalRead(SOS_PIN) == LOW;
  if (raw != lastRaw) { lastRaw = raw; lastChange = now; }
  if (now - lastChange >= SOS_DEBOUNCE_MS && raw != pressed) {
    pressed = raw;
    if (pressed) {
      if (!sosLatched) { sosLatched = true; holdArmed = false; Serial.println("# SOS latched"); }
      else { holdArmed = true; pressStart = now; }       // already latched: this press may clear it
    }
  }
  if (pressed && holdArmed && now - pressStart >= SOS_CLEAR_HOLD_MS) {
    sosLatched = false; holdArmed = false; Serial.println("# SOS cleared");
  }
#endif
}

static void serialCommands() {               // test method with no button: 's' = SOS on, 'c' = clear
  while (Serial.available()) {
    char c = Serial.read();
    if (c == 's') { sosLatched = true;  Serial.println("# SOS latched (serial)"); }
    if (c == 'c') { sosLatched = false; Serial.println("# SOS cleared (serial)"); }
  }
}

// ---------------- Arduino ----------------
void setup() {
  setCpuFrequencyMhz(CPU_MHZ);               // before Serial.begin so the UART divider is right
  Serial.begin(115200);
  bootId=esp_random();
  Wire.begin(I2C_SDA_PIN, I2C_SCL_PIN); Wire.setClock(400000); Wire.setTimeOut(15);

  // MPU6050 init and gyro calibration: unchanged. Keep the band still for ~2 s after power-up.
  writeReg(0x6B, 0x00); writeReg(0x1A, 0x03); writeReg(0x1B, 0x10); writeReg(0x1C, 0x10);
  delay(100);
  Serial.println("# Calibrating gyro: keep the sensor still for 2 s...");
  int16_t d[7]; double s[3] = {0, 0, 0}; int n = 0;
  for (int i = 0; i < 100; i++) { if (readRaw(d)) { for (int k = 0; k < 3; k++) s[k] += d[4 + k]; n++; } delay(20); }
  if (n == 0) Serial.println("# ERROR: MPU6050 not responding. Check wiring.");
  else { for (int k = 0; k < 3; k++) gOff[k] = s[k] / n; imuOk = true; }

  // MAX30102 initialization and startup messages from your original sketch
  Serial.println("Heart Rate Monitoring System");
  Serial.println("Initializing MAX30102...");

  ppgOk=particleSensor.begin(Wire, I2C_SPEED_FAST);
  if (!ppgOk) Serial.println("# MAX30102 unavailable; other sensors will continue");
  else {
    particleSensor.setup(0x1F, 4, 2, 100, 411, 4096);
    particleSensor.setPulseAmplitudeGreen(0);
    particleSensor.setPulseAmplitudeRed(0x1F);
    particleSensor.setPulseAmplitudeIR(0x1F);
  }

#if SOS_PIN >= 0
  pinMode(SOS_PIN, INPUT_PULLUP);
#endif

  ringMtx = xSemaphoreCreateMutex();
  i2cMtx = xSemaphoreCreateMutex();
  if (!ringMtx || !i2cMtx) { Serial.println("# Mutex allocation failed"); return; }
  if (xTaskCreatePinnedToCore(samplerTask, "imu", 4096, nullptr, 3, nullptr, 1)!=pdPASS) { Serial.println("# Sampler task allocation failed"); return; }
  if (ppgOk && xTaskCreatePinnedToCore(ppgTask, "ppg", 4096, nullptr, 2, nullptr, 1)!=pdPASS) Serial.println("# PPG task allocation failed; BPM unavailable");

#if NETWORK_ENABLED
  if (!strcmp(WIFI_SSID,"YOUR_WIFI_SSID") || !strcmp(MQTT_HOST,"YOUR_BROKER_HOST") || !strstr(MQTT_ROOT_CA,"BEGIN CERTIFICATE")) { Serial.println("# Configure secrets.h and MQTT CA before networking"); return; }
  WiFi.mode(WIFI_STA);
  esp_wifi_set_ps(WIFI_PS_MODE);
#ifdef WIFI_TX_POWER
  WiFi.setTxPower(WIFI_TX_POWER);
#endif
  WiFi.setAutoReconnect(true);
  if (esp_now_init() == ESP_OK) esp_now_register_recv_cb(onDataRecv);
  else Serial.println("# ERROR: ESP-NOW init failed, ble will be null");
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  lastWifiTry = millis();
  configTime(0, 0, "pool.ntp.org", "time.google.com");   // unix time; timestamp is null until synced

  tlsClient.setCACert(MQTT_ROOT_CA);                     // certificate and hostname verification
  tlsClient.setHandshakeTimeout(30);
  mqtt.setServer(MQTT_HOST, MQTT_PORT);                 // use the hostname, not an IP address (TLS SNI)
  mqtt.setKeepAlive(MQTT_KEEPALIVE_S);
  mqtt.setSocketTimeout(10);
  if (!mqtt.setBufferSize(MQTT_BUF_BYTES)) { Serial.println("# MQTT buffer allocation failed"); return; }
  TaskHandle_t net=nullptr;
  if (xTaskCreatePinnedToCore(netTask, "net", 12288, nullptr, 2, &net, 0)==pdPASS) netTaskHandle.store(net);
  else Serial.println("# Network task allocation failed");
#endif
  Serial.printf("# Ready. imu=%d ppg=%d cpu=%d MHz\n", imuOk, ppgOk, getCpuFrequencyMhz());
  
}

void loop() {                                // core 1, low priority: serial output, SOS
  uint32_t now = millis();
  sosPoll(now);
  serialCommands();


  // Geofence label, same hysteresis as your tag sketch. "not available" = no beacon (never reported as safe).
  // Serial only: the MQTT payload carries just the RSSI; the backend decides the real geofence.
  static int zone = 0, confirmedZone=0;                       // 0 not available, 1 inside, 2 outside
  static uint32_t lastZone = 0, lastGeoPrint = 0;
  static const char *ZN[] = {"not available", "inside", "outside"};
  if (now - lastZone >= 250) {
    lastZone = now;
    int r = 0; bool a = readAnchor(r);
    int nz = zone;
    if (!a) nz = 0;
    else {
      if(r>=GEO_ENTER_RSSI) confirmedZone=1;
      else if(r<GEO_EXIT_RSSI) confirmedZone=2;
      nz=confirmedZone;
    }
    bool changed = (nz != zone);
    zone = nz;
    if (SERIAL_PRINT_GEO && (changed || (GEO_PRINT_SEC > 0 && now - lastGeoPrint >= GEO_PRINT_SEC * 1000UL))) {
      lastGeoPrint = now;
      if (a) Serial.printf("geofence: %s (RSSI %d dBm)\n", ZN[zone], r);
      else   Serial.println("geofence: not available");
    }
  }

#if SERIAL_STATUS_SEC > 0
  static uint32_t lastStatus = 0;
  if (now - lastStatus >= SERIAL_STATUS_SEC * 1000UL) {
    lastStatus = now;
    int r = 0; bool a = readAnchor(r);
    Serial.printf("# [status] wifi=%d mqtt=%d pub=%lu fail=%lu oversize=%lu dropped=%lu imuFail=%lu beacons=%lu anchor=%s%d zone=%s sos=%d heap=%u\n",
                  (int)wifiUp.load(), (int)mqttUp.load(), (unsigned long)published.load(), (unsigned long)pubFail.load(),
                  (unsigned long)oversize.load(), (unsigned long)droppedBatches.load(), (unsigned long)imuFails.load(), (unsigned long)beaconCount.load(),
                  a ? "" : "null/", a ? r : 0, ZN[zone], (int)sosLatched.load(), ESP.getFreeHeap());
  }
#endif
  vTaskDelay(pdMS_TO_TICKS(10));
}