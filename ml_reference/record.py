"""Record labelled trials from the ESP32 (USB serial) into data/raw/*.csv.
File name pattern: <label>__<subject>__<NNN>.csv  e.g. fall_forward__s1__003.csv
Anything whose label starts with 'fall' is treated as a fall; the rest is normal activity.
"""
import argparse, os, time
from common import load_config, parse_line
import serial

ap = argparse.ArgumentParser()
ap.add_argument("--port"); ap.add_argument("--subject", default="s1")
ap.add_argument("--duration", type=float, default=12)
ap.add_argument("--out", default="data/raw")
a = ap.parse_args()
cfg = load_config()
port = a.port or cfg["serial"]["port"]
os.makedirs(a.out, exist_ok=True)

with serial.Serial(port, cfg["serial"]["baud"], timeout=1) as ser:
    print("Connected. Labels e.g.: fall_forward fall_backward fall_left fall_right fall_slump "
          "walk sit_fast lie_down stairs pickup wave clap shuffle")
    while True:
        label = input("\nLabel (blank to quit): ").strip().replace(" ", "_")
        if not label:
            break
        n = len([f for f in os.listdir(a.out) if f.startswith(f"{label}__{a.subject}__")]) + 1
        for c in (3, 2, 1):
            print(c, end=" ", flush=True); time.sleep(1)
        print("GO")
        ser.reset_input_buffer()
        rows, t0 = [], time.time()
        while time.time() - t0 < a.duration:
            s = parse_line(ser.readline().decode(errors="ignore"))
            if s:
                rows.append(s)
        path = os.path.join(a.out, f"{label}__{a.subject}__{n:03d}.csv")
        with open(path, "w") as f:
            f.write("t_ms,ax,ay,az,gx,gy,gz\n")
            for t, v in rows:
                f.write(f"{t:.0f}," + ",".join(f"{x:.4f}" for x in v) + "\n")
        print(f"Saved {path} ({len(rows)} samples, ~{len(rows)/a.duration:.0f} Hz). "
              f"{'OK' if len(rows) > 0.9 * 50 * a.duration else 'WARNING: low rate, check connection'}")
