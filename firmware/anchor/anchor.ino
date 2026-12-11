// Matching replacement ESP-NOW anchor; original anchor sketch was not provided.
// Arduino ESP32 core 3.x. Joins the same Wi-Fi AP to track its channel.
#include <Arduino.h>
#include <WiFi.h>
#include <esp_now.h>
#include <esp_wifi.h>
#if __has_include("secrets.h")
#include "secrets.h"
#else
#include "secrets.example.h"
#endif
struct __attribute__((packed)) AnchorBeacon { uint32_t magic; uint32_t seq; char id[12]; };
static const uint8_t broadcastMac[6]={0xff,0xff,0xff,0xff,0xff,0xff};
static AnchorBeacon beacon={0x53414831UL,0,"anchor-01"};
static bool ready=false;
static uint32_t lastSend=0,lastTry=0;
void setup(){
  Serial.begin(115200);
  if(!strcmp(WIFI_SSID,"YOUR_WIFI_SSID")){Serial.println("Configure anchor/secrets.h");return;}
  WiFi.mode(WIFI_STA); WiFi.begin(WIFI_SSID,WIFI_PASS); esp_wifi_set_ps(WIFI_PS_NONE);
  if(esp_now_init()!=ESP_OK){Serial.println("ESP-NOW initialization failed");return;}
  esp_now_peer_info_t peer={}; memcpy(peer.peer_addr,broadcastMac,6); peer.channel=0; peer.ifidx=WIFI_IF_STA; peer.encrypt=false;
  if(esp_now_add_peer(&peer)!=ESP_OK){Serial.println("ESP-NOW peer initialization failed");return;}
  ready=true;
}
void loop(){
  if(!ready){delay(1000);return;}
  uint32_t now=millis();
  if(WiFi.status()!=WL_CONNECTED){if(now-lastTry>=10000){lastTry=now;WiFi.reconnect();}delay(50);return;}
  if(now-lastSend>=500){lastSend=now; beacon.seq++; esp_err_t r=esp_now_send(broadcastMac,(const uint8_t*)&beacon,sizeof beacon); if(r!=ESP_OK)Serial.printf("ESP-NOW send error: %d\n",(int)r); else if(beacon.seq%20==0)Serial.printf("anchor-01 seq=%lu channel=%d\n",(unsigned long)beacon.seq,WiFi.channel());}
  delay(10);
}
