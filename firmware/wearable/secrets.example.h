#pragma once
// Copy to secrets.h. Fill actual values on your own computer. Never commit secrets.h.
#define WIFI_SSID "YOUR_WIFI_SSID"
#define WIFI_PASS "YOUR_WIFI_PASSWORD"
#define MQTT_HOST "YOUR_BROKER_HOST"
#define MQTT_USER "YOUR_WEARABLE_USERNAME"
#define MQTT_PASS "YOUR_WEARABLE_PASSWORD"
// Paste the trusted PEM CA certificate provided for your EMQX deployment here.
// Include BEGIN/END CERTIFICATE lines. Do not use a private key or disable verification.
static const char MQTT_ROOT_CA[] = R"PEM(
PASTE_TRUSTED_EMQX_CA_PEM_HERE
)PEM";
