"""Train the fall classifier on data/raw/*.csv and evaluate by recording (never by window)."""
import argparse, glob, os
import numpy as np, joblib
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import GroupKFold
from common import load_config
from features import window_features

ap = argparse.ArgumentParser()
ap.add_argument("--data", default="data/raw"); ap.add_argument("--out", default="models/fall_rf.joblib")
a = ap.parse_args()
cfg = load_config()
FS = cfg["sampling_rate_hz"]; WIN = int(cfg["window_s"] * FS); STEP = int(cfg["step_s"] * FS)
SENSORS = cfg["sensors"]
rng = np.random.default_rng(0)


def load_recording(path):
    d = np.genfromtxt(path, delimiter=",", skip_header=1)
    t = (d[:, 0] - d[0, 0]) / 1000.0
    grid = np.arange(0, t[-1], 1.0 / FS)                      # resample to a uniform rate
    return np.stack([np.interp(grid, t, d[:, i]) for i in range(1, 7)], axis=1)


def rotate(w, max_deg=15):
    ax = rng.normal(size=3); ax /= np.linalg.norm(ax)
    th = np.radians(rng.uniform(-max_deg, max_deg))
    K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]])
    R = np.eye(3) + np.sin(th) * K + (1 - np.cos(th)) * K @ K
    return np.hstack([w[:, :3] @ R.T, w[:, 3:] @ R.T])


def augment(w):
    w = rotate(w) * rng.uniform(0.9, 1.1)
    return w + rng.normal(0, 1, w.shape) * np.array([0.02] * 3 + [2.0] * 3)


def feats(w):
    return window_features({"imu": w}, SENSORS, FS)


files = sorted(glob.glob(os.path.join(a.data, "*.csv")))
assert files, f"No CSV files in {a.data}"
W, y, groups, rec_is_fall = [], [], [], {}
for gi, f in enumerate(files):
    name = os.path.basename(f)
    is_fall = name.startswith("fall")
    rec_is_fall[gi] = is_fall
    data = load_recording(f)
    pk = int(np.argmax(np.linalg.norm(data[:, :3], axis=1)))
    for s in range(0, len(data) - WIN + 1, STEP):
        if is_fall:
            if not (s <= pk < s + WIN):          # only windows that contain the impact are 'fall'
                continue
            lab = 1
        else:
            lab = 0
        W.append(data[s:s + WIN]); y.append(lab); groups.append(gi)
W, y, groups = np.array(W), np.array(y), np.array(groups)
print(f"{len(files)} recordings ({sum(rec_is_fall.values())} fall) -> {len(y)} windows "
      f"({y.sum()} fall / {(y == 0).sum()} normal)")


def make_model():
    return RandomForestClassifier(n_estimators=300, min_samples_leaf=2,
                                  class_weight="balanced", random_state=0, n_jobs=-1)


def fit(Wtr, ytr):
    Xs, ys = [], []
    for w, l in zip(Wtr, ytr):
        for ww in [w] + [augment(w) for _ in range(4 if l == 1 else 1)]:
            Xs.append(feats(ww)[1]); ys.append(l)
    m = make_model(); m.fit(np.array(Xs), np.array(ys)); return m


thr = cfg["alert"]["threshold"]
n_splits = min(5, len(set(groups)))
if n_splits >= 2:
    prob = np.zeros(len(y))
    for tr, te in GroupKFold(n_splits=n_splits).split(W, y, groups):
        if len(set(y[tr])) < 2:
            continue
        m = fit(W[tr], y[tr])
        prob[te] = m.predict_proba(np.array([feats(w)[1] for w in W[te]]))[:, 1]
    pred = prob >= thr
    tp = int((pred & (y == 1)).sum()); fn = int((~pred & (y == 1)).sum())
    fp = int((pred & (y == 0)).sum()); tn = int((~pred & (y == 0)).sum())
    print(f"\nCross-validation (grouped by recording, threshold {thr}):")
    print(f"  window-level: fall recall {tp/max(tp+fn,1):.2f}, precision {tp/max(tp+fp,1):.2f}")
    hours = (y == 0).sum() * cfg["step_s"] / 3600
    print(f"  false-alarm windows per hour of normal activity: {fp/max(hours,1e-9):.1f}")
    falls = [g for g in set(groups) if rec_is_fall[g]]; norms = [g for g in set(groups) if not rec_is_fall[g]]
    det = sum(pred[groups == g].any() for g in falls); fa = sum(pred[groups == g].any() for g in norms)
    print(f"  recording-level: {det}/{len(falls)} falls detected, {fa}/{len(norms)} normal recordings triggered a false alarm")
else:
    print("Need at least 2 recordings for cross-validation; skipping.")

final = fit(W, y)
names = feats(W[0])[0]
joblib.dump({"model": final, "feature_names": names, "fs": FS, "win": WIN, "step": STEP,
             "sensors": SENSORS}, a.out)
imp = sorted(zip(final.feature_importances_, names), reverse=True)[:6]
print("\nTop features:", ", ".join(f"{n} ({v:.2f})" for v, n in imp))
print(f"Saved model -> {a.out}")
