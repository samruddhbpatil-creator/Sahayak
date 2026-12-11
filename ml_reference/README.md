# SahayaK fall detection (MPU6050 + ESP32 -> Python)

## 0. Setup (once)
    pip install -r requirements.txt
Arduino IDE: install the ESP32 board package. Wire MPU6050: VCC->3V3, GND->GND, SDA->GPIO21, SCL->GPIO22, AD0->GND.

## 1. Check the sensor
Flash `firmware/imu_serial/imu_serial.ino`. Open Serial Monitor at 115200.
Flat and still: one accel axis ~1.0, others ~0, gyro ~0. If you see "not responding", check wiring.
Set `serial.port` in config.yaml (COM3, /dev/ttyUSB0 ...). Close the Serial Monitor before running Python.

## 2. Record data (strap on the wrist)
    python record.py --subject s1
Type a label, then perform the action for 12 s. Names starting with `fall` count as falls.
Stay still ~2 s, fall onto a mattress at about 3-6 s, then stay still after. Aim for 12-15 falls
(forward, backward, left, right, slump) and 15-20 normal (walk, sit_fast, lie_down, stairs, pickup,
wave, clap, shuffle). Use 2+ people if possible. Files go to data/raw/.

## 3. Train and evaluate
    python train.py
Evaluation is grouped by recording. Look at recording-level detection and false alarms.
No real data yet? `python make_demo_data.py` creates SYNTHETIC files to test the code
(delete data/raw/*.csv before recording real data; synthetic scores mean nothing).

## 4. Real time
    python live.py                 # over USB
Prints p(fall) every 0.5 s and a FALL ALERT when 2 of the last 3 windows agree.

## 5. Wireless (matches the SahayaK architecture)
Install Mosquitto on the PC (allow LAN connections), edit WiFi/broker in `firmware/imu_mqtt/imu_mqtt.ino`, flash it, then:
    python live.py --source mqtt
Only the transport changed; the model and logic are identical.
Set `mongodb.enabled: true` in config.yaml to save alert events (with the raw window) to MongoDB.

## Adding a sensor later (heart rate, SpO2, temperature)
1. Write an extractor in features.py with the same signature and register it in EXTRACTORS.
2. Add its name to `sensors:` in config.yaml and feed its window in live.py/train.py.
3. Retrain.

## Known limits (state these in the review)
- Tested on a small dataset; shows feasibility, not clinical reliability.
- Wrist placement is noisy; waving/clapping are the main false-alarm risks.
- Retrain whenever the sensor, strap position, or sampling rate changes.

## Dashboard (live status + alert log)
Open two black windows in this folder:
    window 1:  python live.py
    window 2:  streamlit run dashboard.py
The browser page shows Normal / FALL DETECTED, the fall probability, the last 2 s of acceleration, and an alert log.

## Troubleshooting
| Problem | Fix |
|---|---|
| No COM port in Arduino IDE / Device Manager | Charge-only cable: try another. Install CP2102 or CH340 driver. Replug. |
| Upload stuck at "Connecting..." | Hold the BOOT button on the ESP32 until upload starts. |
| "MPU6050 not responding" | Recheck SDA->GPIO21, SCL->GPIO22, VCC->3V3, GND, AD0->GND. Check solder joints on the header pins. |
| Python: "could not open port" | Close the Arduino Serial Monitor. Check config.yaml port matches. |
| record.py says low rate WARNING | Bad cable/loose wire. Re-record. |
| train.py: "No CSV files" | Recordings must be in data/raw/. |
| train.py: error about few recordings | Record more; you need both fall_* and normal files. |
| Many false alarms | Record more of the activity that triggers it (wave, clap, sit_fast). Raise alert.threshold in config.yaml (e.g. 0.8). |
| Missed falls | Record more falls with different directions. Lower threshold (e.g. 0.5). Retrain. |
| Retrain needed when | Strap position, sensor, or sampling rate changes. |
