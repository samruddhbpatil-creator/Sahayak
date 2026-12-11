"""Real-time fall detection. Reads the sample stream (USB serial or MQTT), keeps a 2 s buffer,
predicts every 0.5 s, and raises an alert if k of the last n windows say 'fall'."""
import argparse, json, os, time
from collections import deque
import numpy as np, joblib
from common import load_config, serial_samples, mqtt_samples
from features import window_features

ap = argparse.ArgumentParser()
ap.add_argument("--source", choices=["serial", "mqtt"], default="serial")
ap.add_argument("--port"); ap.add_argument("--model", default="models/fall_rf.joblib")
a = ap.parse_args()
cfg = load_config()
bundle = joblib.load(a.model)
model, FS, WIN, STEP = bundle["model"], bundle["fs"], bundle["win"], bundle["step"]
thr = cfg["alert"]["threshold"]; k, n = cfg["alert"]["k_of_n"]; cooldown = cfg["alert"]["cooldown_s"]

coll = None
if cfg["mongodb"]["enabled"]:
    from pymongo import MongoClient
    coll = MongoClient(cfg["mongodb"]["uri"])[cfg["mongodb"]["db"]][cfg["mongodb"]["collection"]]

if a.source == "serial":
    stream = serial_samples(a.port or cfg["serial"]["port"], cfg["serial"]["baud"])
else:
    m = cfg["mqtt"]; stream = mqtt_samples(m["broker"], m["port"], m["topic"])

os.makedirs("data", exist_ok=True)
hist = deque(maxlen=120)           # recent p(fall) values for the dashboard


def write_state(p, status, am, alert_ts):
    st = {"ts": time.time(), "p": p, "status": status, "hist": list(hist),
          "am": [round(float(v), 3) for v in am], "last_alert": alert_ts}
    with open("data/live_state.json.tmp", "w") as f:
        json.dump(st, f)
    os.replace("data/live_state.json.tmp", "data/live_state.json")


buf = deque(maxlen=WIN); votes = deque(maxlen=n); since = 0; last_alert = 0
print(f"Listening ({a.source}) ... window {WIN/FS:.1f}s, step {STEP/FS:.1f}s, threshold {thr}")
for t_ms, vals in stream:
    buf.append(vals); since += 1
    if len(buf) < WIN or since < STEP:
        continue
    since = 0
    t0 = time.perf_counter()
    _, x = window_features({"imu": np.array(buf)}, bundle["sensors"], FS)
    p = float(model.predict_proba(x.reshape(1, -1))[0, 1])
    votes.append(p >= thr)
    ms = (time.perf_counter() - t0) * 1000
    status = "FALL?" if votes[-1] else "normal"
    hist.append(round(p, 3))
    write_state(p, status, np.linalg.norm(np.array(buf)[:, :3], axis=1), last_alert or None)
    print(f"\rp(fall)={p:.2f}  {status:7s} ({ms:.1f} ms)   ", end="", flush=True)
    if sum(votes) >= k and time.time() - last_alert > cooldown:
        last_alert = time.time()
        print(f"\n*** FALL ALERT  p={p:.2f}  device_t={t_ms:.0f} ms ***")
        with open("data/events.jsonl", "a") as f:
            f.write(json.dumps({"ts": time.time(), "device_t_ms": t_ms, "p_fall": round(p, 3)}) + "\n")
        if coll is not None:
            coll.insert_one({"ts": time.time(), "device_t_ms": t_ms, "p_fall": p,
                             "window": np.array(buf).round(3).tolist()})
