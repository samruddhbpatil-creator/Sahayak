# SahAyak — integrated wearable monitoring prototype

A single portable repository for ESP32 sensor firmware, MQTT transport, original Random Forest fall detection, FastAPI processing and a responsive HTML/CSS/JavaScript dashboard. MongoDB and Groq are optional. The dashboard works without either; no Node.js is required.

**Prototype only.** The model and sensor signals are not clinically validated. Missing data, a normal model output, or a geofence label do not establish a person's safety. Never rely on this as the sole emergency response system. Use recorded or synthetic data to demonstrate falls, not actual falls.

## 1. Fastest Windows setup

Extract the ZIP and open the `SahAyak` folder in VS Code (the folder containing `main.py`, `setup.ps1`, and `requirements.txt`). Use Python 3.11, 3.12, or 3.13. Python 3.11 is recommended if you also want to use the original scikit-learn training tools.

In the PowerShell terminal:

```powershell
Get-Location
Get-ChildItem
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1
```

The setup script creates a machine-local virtual environment, moves an unusable old `.venv` aside, installs dependencies, and creates local config files only if missing. It does not overwrite existing credentials. Internet is required for pip installation. To install only the local demo dependencies, add `-LocalOnly` to the setup command. Install full requirements before enabling cloud services.

Manual equivalent (if Python 3.11 is installed):

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Use `.\.venv\Scripts\python.exe` instead of a global `python`; activation is optional. Never copy `.venv` from someone else's computer. Re-run setup if it points to an old username or missing executable.

## 2. Launch the complete dashboard without hardware

```powershell
.\.venv\Scripts\python.exe -m scripts.run_demo
```

Open http://127.0.0.1:8000/. The isolated local demo automatically selects `test-band-01`, generates synthetic IMU data every three seconds, processes it with the real fitted model and demonstrates SOS and anchor transitions. It does **not** publish to MQTT or invent heart rate/SpO2. Stop with Ctrl+C.

Run checks in another terminal from the same folder:

```powershell
.\.venv\Scripts\python.exe -m scripts.inspect_model
.\.venv\Scripts\python.exe -m scripts.test_connections
.\.venv\Scripts\python.exe -m pytest tests -q
.\.venv\Scripts\python.exe -m scripts.local_demo
```

The cloud connection test skips disabled services. Unit tests requiring local state should be run with `DEMO_ENABLED=false`, `MQTT_ENABLED=false`, `MONGO_ENABLED=false`, `GROQ_ENABLED=false` in `.env` (the defaults). The browser demo command overrides those settings for its own process only. Run the server and tests separately; tests do not require a running server.

## 3. Live ESP32 setup (Arduino IDE 2.x)

See [docs/FIRMWARE.md](docs/FIRMWARE.md) for wiring, firmware upload, libraries and MQTT certificate configuration. Two independent sketches are included:

- `firmware/wearable/wearable.ino`: original wearable firmware adapted to 3-second batches, boot identifier, valid PPG snapshots, verified TLS, larger buffer and failure handling.
- `firmware/anchor/anchor.ino`: new matching ESP-NOW beacon replacement, because the original anchor sketch was not supplied. It joins the same 2.4 GHz Wi-Fi network as the wearable and broadcasts `anchor-01` every 500 ms.

The wearable uses a classic dual-core ESP32 (e.g. ESP32 DevKit V1). Confirm your board and GPIOs before uploading; these sketches have not been compiled on the real Arduino toolchain in the current review environment. Use USB/low-voltage modules, verify breakout power and wiring specifications, and disconnect power before wiring. Do not use an unsupported board or connect to mains.

## 4. Connect to EMQX

In the existing `.env` file:

```env
DEMO_ENABLED=false
MQTT_ENABLED=true
MQTT_HOST=YOUR_EMQX_HOSTNAME
MQTT_PORT=8883
MQTT_USER=YOUR_BACKEND_SUBSCRIBER_USERNAME
MQTT_PASSWORD=YOUR_BACKEND_SUBSCRIBER_PASSWORD
MQTT_TOPIC=sahayak/+/raw
MQTT_CLIENT_ID=sahayak-backend
MONGO_ENABLED=false
GROQ_ENABLED=false
```

Use the broker hostname only, not a URL or an IP address. Configure distinct wearable-publisher and backend-subscriber credentials in EMQX. Give each only required topic permissions. `MQTT_CA_FILE` is optional; if your broker uses a CA not in certifi, point it to the trusted CA PEM (relative to project root or absolute). Never disable certificate verification. Configure the matching Wi-Fi and broker credentials in `firmware/wearable/secrets.h` and the trusted broker CA there too. Restart the backend after editing `.env`.

```powershell
.\.venv\Scripts\python.exe -m scripts.test_connections
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000/ and select `band-01`. Both `main:app` and `dashboard:app` work (the latter is a compatibility alias). MongoDB is not required for live readings. Temporary RAM data is lost on restart. Only one backend worker/process should subscribe with this client ID.

With the server running, use a second terminal:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health
Invoke-RestMethod http://127.0.0.1:8000/api/latest | ConvertTo-Json -Depth 8
Invoke-RestMethod http://127.0.0.1:8000/api/sensors | ConvertTo-Json -Depth 8
```

`mqtt_connected=true` means MQTT subscription acknowledged, not that a wearable has sent data. Confirm the actual packet counter, received timestamp and 150 samples per complete batch. An unavailable sensor should remain null. Do not use `0.0.0.0` or expose these unauthenticated health-data endpoints publicly. For teammate access, run their own clone locally rather than exposing a live monitoring server until authentication and privacy controls are implemented.

## 5. MQTT test publisher

Stop the local demo, enable MQTT in `.env`, and start the live server. Open another terminal. For this script use a broker test-publisher credential (or local config override) with permission for `sahayak/test-band-01/raw`. Do not give the backend subscriber unnecessary production publish permissions.

```powershell
.\.venv\Scripts\python.exe -m scripts.mock_wearable --scenario normal --count 5
.\.venv\Scripts\python.exe -m scripts.mock_wearable --scenario sos --count 5
.\.venv\Scripts\python.exe -m scripts.mock_wearable --scenario geofence-exit --count 5
.\.venv\Scripts\python.exe -m scripts.mock_wearable --scenario anchor-lost --count 5
.\.venv\Scripts\python.exe -m scripts.mock_wearable --scenario recorded-fall --csv "C:\path\to\your\recording.csv" --count 5
```

Select `test-band-01` on the dashboard. Replay uses the original recorded six sensor columns, resampled in the mock transport at 20 ms intervals; only replay already-50-Hz recordings, and remember that replay does not demonstrate clinical accuracy. The private recording dataset is deliberately not included. Use your team's existing trusted recordings locally and do not upload them to GitHub. No person needs to perform an actual fall.

## 6. Data contract and architecture

```
MPU6050 + MAX30102 + SOS + ESP-NOW anchor
       | 50 Hz IMU; 150 rows / 3 s, MQTT TLS
       v
EMQX: sahayak/band-01/raw
       v
MQTTSubscriber -> schema validation -> bounded queue
       v
DataProcessor -> portable Random Forest, RSSI hysteresis, PPG, SOS
       |                       |
       v                       v
RAM latest/raw/history       Optional MongoDB Atlas
       v
FastAPI (same origin) -> frontend/index.html
```

Each MQTT batch contains `device_id`, `seq`, optional `boot_id`, `timestamp` (Unix seconds or null), `imu` (`sample_rate_hz`, `samples`), `ppg` (`red`, `ir`, `bpm`, `spo2`), `ble` (`anchor_id`, `rssi`, legacy field name for ESP-NOW), `sos`. Each IMU row is `[uptime_ms, ax, ay, az, gx, gy, gz]`; acceleration is g, gyro is deg/s. Incomplete batches are accepted, gaps invalidate affected inference buffers. SpO2 is intentionally null because no valid SpO2 algorithm is implemented. Red/IR are raw optical counts when contact and sensor freshness are valid. BPM is an unvalidated four-beat average; it may be unavailable while acquiring contact or after signal loss.

### Original model preserved

`models/fall_rf.joblib` is the exact original fitted forest (300 trees; trained with scikit-learn 1.3.1). `services/features.py` is the original feature code unchanged. The runtime uses `models/fall_rf.npz` plus `fall_rf.json`, which contain the same tree topology, thresholds and normalized class weights. This removes version-sensitive pickle loading from normal operation. No retraining occurred. Source model and portable model checksums are recorded in the JSON manifest. Comparison against original tree leaf counts on 625 feature vectors gave zero maximum absolute probability difference in this environment. This is numerical equivalence, not clinical validation or an accuracy estimate.

The model still uses 100-sample windows, 25-sample stride, 16 features, threshold .6, 2-of-3 voting and five-second cooldown. First continuous full batch yields 3 windows, subsequent full batches yield 6. Original training source is in `ml_reference/`; for optional re-export use a separate Python 3.11 environment with `requirements-ml.txt` and run `python -m scripts.export_model` from the root. Only load the trusted original joblib; never deserialize untrusted model files.

### Backend API

| Method | Endpoint | Meaning |
|---|---|---|
| GET | `/` | Integrated dashboard |
| GET | `/docs` | FastAPI interactive API |
| GET | `/api/latest?device_id=band-01` | Latest processed state |
| GET | `/api/sensors?device_id=band-01` | Latest raw batch, PPG and packet/sample counters |
| GET | `/api/history?device_id=band-01&limit=100` | Historical summaries, newest first |
| GET | `/api/alerts?device_id=band-01` | Alert list |
| POST | `/api/alerts/{id}/acknowledge` | Record acknowledgement, not emergency resolution |
| POST | `/api/chat` | Local status summary; optional generic AI explanation only for test device |
| GET | `/api/health` | Subscription, database, model and demo status |

The dashboard polls every 3 s; accelerometer/gyroscope charts show the latest batch; history charts show reported BPM and peak model probability. Null or stale data are not replaced with normal readings. Backend stale timeout 9 s, offline timeout 15 s; RSSI entry -66 dBm, exit below -73 dBm (calibrate at venue). A lost anchor is UNKNOWN, not a reliable outside determination.

## 7. Optional MongoDB and Groq

MongoDB: set `MONGO_ENABLED=true`, `MONGO_URI` to your Atlas URI, and `MONGO_DB=sahayak`. Add your current IP and grant the user appropriate read/write permissions. Collections are telemetry, device_state and alerts. It stores summary telemetry rather than raw IMU batches. History retention defaults to seven days; this is not a complete healthcare persistence solution.

Groq: set `GROQ_ENABLED=true`, `GROQ_API_KEY`, and an available `GROQ_MODEL` after testing. The service deliberately returns local device summaries and does not send health data or user-entered questions to the external provider; optional AI is only a generic explanation for the test device. Do not enable external handling of personal health information without appropriate privacy and consent controls.

## 8. Validation and troubleshooting

See [docs/VALIDATION.md](docs/VALIDATION.md). Python tests, firmware JSON host tests and offline browser fixture checks were performed; actual Arduino build, upload, physical sensor accuracy, live EMQX/MongoDB/Groq, and full hardware demo are not yet verified. This is not a zero-bug or production certification.

- `No Python at C:\Users\...`: recreate the local `.venv` using setup; do not transfer it between machines.
- Missing `requirements.txt` or `dashboard`: navigate into the extracted root containing `main.py`; there is only one integrated root.
- Port 8000 occupied: stop the earlier server or run with `--port 8001` and use the matching browser URL.
- MQTT disconnected: check broker hostname, port 8883, user permissions, TLS CA, clock and internet access.
- MQTT connected but no wearable data: confirm `band-01`, ESP32 serial publication count, EMQX topic, current timestamp, and valid JSON.
- BPM missing: check MAX30102 wiring/contact; allow time for beats. SpO2 stays null by design.
- Anchor unknown: both ESP32s must share the same 2.4 GHz Wi-Fi channel; verify anchor serial status.

## 9. GitHub

Follow [docs/GITHUB.md](docs/GITHUB.md). The included `.gitignore` excludes credentials, virtual environments, logs and recordings. Start with a private repository. The ZIP contains source, model, config templates, documentation, test fixtures and dependency manifests, not private credentials, installed IDEs, toolchains, or virtual environments.
