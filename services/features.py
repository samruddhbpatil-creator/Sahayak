"""Feature extraction. One extractor per sensor type, all behind the same interface:
    extractor(window: np.ndarray (N, n_channels), fs: float) -> dict[str, float]
To add a sensor, write an extractor, register it in EXTRACTORS, and list it in config.yaml.
"""
import numpy as np


def imu_features(w, fs):
    acc, gyr = w[:, :3], w[:, 3:6]
    am = np.linalg.norm(acc, axis=1)          # acceleration magnitude (g), orientation-independent
    gm = np.linalg.norm(gyr, axis=1)          # gyro magnitude (deg/s)
    n = len(am)
    pk = int(np.argmax(am))                   # impact candidate

    pre = am[max(0, pk - int(0.5 * fs)):pk]
    freefall_min = float(pre.min()) if len(pre) else float(am.min())

    post = am[pk + int(0.3 * fs): pk + int(1.0 * fs)]
    has_post = len(post) >= 5
    post_std = float(post.std()) if has_post else float(am.std())   # neutral if unseen
    post_len = (n - pk) / fs

    k = max(1, int(0.3 * fs))
    a0, a1 = acc[:k].mean(axis=0), acc[-k:].mean(axis=0)
    cos = np.dot(a0, a1) / (np.linalg.norm(a0) * np.linalg.norm(a1) + 1e-9)
    tilt_change = float(np.degrees(np.arccos(np.clip(cos, -1, 1))))

    return {
        "am_max": float(am.max()), "am_min": float(am.min()), "am_mean": float(am.mean()),
        "am_std": float(am.std()), "am_range": float(np.ptp(am)),
        "jerk_max": float(np.abs(np.diff(am)).max() * fs),
        "freefall_min": freefall_min,
        "freefall_frac": float((am < 0.6).mean()),
        "impact_frac": float((am > 2.0).mean()),
        "post_std": post_std, "post_len": float(post_len), "has_post": float(has_post),
        "gm_max": float(gm.max()), "gm_mean": float(gm.mean()), "gm_std": float(gm.std()),
        "tilt_change": tilt_change,
    }


EXTRACTORS = {"imu": imu_features}


def window_features(window_by_sensor, sensors, fs):
    """window_by_sensor: {'imu': (N,6) array, ...}. Returns (feature_names, vector)."""
    names, vals = [], []
    for s in sensors:
        d = EXTRACTORS[s](window_by_sensor[s], fs)
        names += [f"{s}_{k}" for k in d]
        vals += list(d.values())
    return names, np.array(vals, dtype=float)
