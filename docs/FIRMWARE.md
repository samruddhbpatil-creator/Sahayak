# Arduino IDE hardware setup

## Board and libraries

Install Arduino IDE 2.x from https://www.arduino.cc/en/software. In Preferences, if needed, add the ESP32 official board manager index `https://espressif.github.io/arduino-esp32/package_esp32_index.json`. Open Boards Manager and install **esp32 by Espressif Systems**, version 3.x, select the actual dual-core classic ESP32 board (ESP32 Dev Module for a compatible DevKit). In Library Manager install **PubSubClient** and **SparkFun MAX3010x Pulse and Proximity Sensor Library**. WiFi, ESP-NOW, Wire, and WiFiClientSecure come with the board core. Arduino core 2.x and single-core variants are not the target of this sketch.

## Wearable wiring (original firmware assignments)

| Module | ESP32 connection |
|---|---|
| MPU6050 SDA, MAX30102 SDA | GPIO21 |
| MPU6050 SCL, MAX30102 SCL | GPIO22 |
| Both GND | GND |
| Sensor breakout supply | Confirm breakout datasheet; use compatible 3.3 V logic, as in original setup |
| MPU6050 AD0 | GND (I2C address 0x68) |
| MAX30102 address | 0x57 |
| SOS pushbutton | GPIO4 to GND, internal pull-up |

Disconnect power before wiring. Do not assume every bare sensor or breakout accepts the same supply voltage. Use suitable low-voltage USB power only. The original design does not require mains wiring.

## Wearable configuration

Copy `firmware/wearable/secrets.example.h` to `firmware/wearable/secrets.h` (setup.ps1 does this automatically if absent). Fill your 2.4 GHz Wi-Fi network, broker hostname and wearable MQTT publish credentials locally. In the PEM raw string, paste the full trusted public CA certificate appropriate for your EMQX deployment, including BEGIN/END CERTIFICATE lines, obtained from your deployment's connection instructions. Do not paste a private key, use an unverified certificate or turn off TLS verification. If config is still a placeholder, the sketch reports the error and does not start MQTT.

Open `firmware/wearable/wearable.ino` in Arduino IDE. The adjacent `.h` files must remain in the same sketch folder. Choose the correct board and USB COM port. Verify/compile, then upload. Open Serial Monitor at 115200 baud. Keep the IMU stationary during the initial two-second gyro calibration. Wait for Wi-Fi, time sync and MQTT connection. The serial logs should show `published seq=... rows=150` for normal complete batches. The firmware skips queued batches older than nine seconds and waits for NTP before secure MQTT connection. `PubSubClient` publishes QoS 0, so packets may be lost; the backend detects sequence gaps. No guaranteed emergency delivery is implied. SOS state is included in the next regular batch (up to about three seconds plus network/processing delay); a separate reliable urgent channel is not implemented. Short press latches SOS, release then hold for three seconds clears; serial `s` and `c` are test commands.

The original MPU6050 ranges are ±8 g and ±1000 deg/s. Shared I2C is protected by a mutex. PPG uses the SparkFun beat detector and four-beat average; IR/red counts and BPM are null when unavailable. Physical timing, sensor accuracy, and the adjusted PPG acquisition code need bench verification. No SpO2 algorithm has been implemented. If the MAX30102 is missing the remaining wearable tasks can continue; the current firmware does not automatically reinitialize a failed sensor after startup.

## Anchor configuration

The original anchor source was not supplied. The included replacement `firmware/anchor/anchor.ino` sends the matching packed beacon (`magic=0x53414831`, sequence, `anchor-01`). It uses the same 2.4 GHz Wi-Fi network as the wearable to stay on the same channel; it needs no MQTT credentials. Copy its `secrets.example.h` to `secrets.h`, fill the Wi-Fi values, select the second ESP32 board/port, compile and upload. The serial monitor reports beacon sequence and channel. RSSI is smoothed by the wearable and classified by the backend. Broadcast beacons are unauthenticated; this geofence is a demo proximity indicator, not a security boundary. If no beacon is heard for 10 seconds, the wearable reports null anchor/RSSI. RSSI thresholds require venue-specific calibration and do not give exact location.

## Verification

After both boards are uploaded and the backend is running, check serial rows, broker topic and `/api/sensors`. Test normal hand movements, finger contact, SOS button and anchor availability. Replay original recorded falls using the test publisher; never stage physical falls. Use actual device output only for live mode. The full Arduino build, flash, sampling jitter, NTP/TLS handshake and hardware operation require your local toolchain and equipment.

References: official ESP-NOW docs https://docs.espressif.com/projects/esp-idf/en/latest/esp32/api-reference/network/esp_now.html ; SparkFun MAX3010x library https://github.com/sparkfun/SparkFun_MAX3010x_Sensor_Library ; PubSubClient https://pubsubclient.knolleary.net/api
