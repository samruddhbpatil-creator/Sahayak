# Validation performed during integration

| Check | Result |
|---|---|
| Original forest + original feature code retained | Included; model digest recorded |
| Portable inference equivalence | PASS, 625 vectors (25 recordings, plus synthetic windows); max absolute probability difference 0 |
| Local pytest suite | PASS, 9 tests |
| Local pipeline smoke test | PASS, model processing, history, SOS and geofence alerts |
| Firmware pure C++ JSON builder | PASS with g++ C++17, 150 rows, 9,823-byte worst-case fixture, null fields and buffer limits |
| Firmware JSON to Pydantic contract | PASS |
| Python syntax compilation | PASS |
| JavaScript syntax check | PASS using Node.js |
| Offline Chromium UI fixtures | PASS, desktop/mobile layout, raw plots, null PPG, real/test selection, no JS page errors |
| Live Chromium navigation to localhost | BLOCKED by the environment's browser policy; local API was tested through FastAPI TestClient instead |
| Full Arduino build/flash | UNVERIFIED: Arduino CLI/board toolchain and hardware absent |
| Live EMQX/MongoDB/Groq | UNVERIFIED: credentials not accessed; cloud libraries unavailable for installation in review environment |
| Windows setup.ps1 on physical PC | UNVERIFIED: Linux review environment |
| Physical sensor accuracy, RSSI calibration and fall accuracy | UNVERIFIED, prototype only |

Environment used for local tests: Python 3.13.5, NumPy 2.3.5, FastAPI 0.128.2, Pydantic 2.13.5, scikit-learn 1.8.0 (only to inspect original tree data, not to run the production prediction path). Old sklearn 1.3.1 pickle inference under 1.8.0 fails because attributes changed; runtime portable tree export avoids this dependency. See `model-verification.txt` for details. No model retraining took place. Original data recordings were used privately for conversion verification and are omitted from this archive. Fixture screenshots (if present) show simulated values only.

To rerun local automated tests: `python -m pytest tests -q`. To rebuild the C++ host test, from the root use `g++ -std=c++17 tests/firmware/test_json.cpp -o test_json` and run `./test_json` (or `test_json.exe` on Windows with g++ installed). This does not replace Arduino board compilation.

Known limitations: no medical-device validation, authentication/authorization for live HTTP, guaranteed MQTT delivery, persistent alerts when RAM mode is selected, precise positioning, or valid SpO2. Current firmware uses the regular 3-second SOS packet, not a separate urgent delivery channel. External AI remains intentionally restricted. The local demo is isolated from actual wearable data.

Optional UI fixture smoke test: install `playwright`, run `python -m playwright install chromium`, and run `python tests/ui_fixture_smoke.py` from the project root. The test supplies fake API responses in an isolated document and never sends them to a real wearable or cloud service.
