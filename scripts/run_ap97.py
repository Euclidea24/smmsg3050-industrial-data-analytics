"""AP push round 1 — physics-margin features + multi-model OOF screening.

Discipline (same as the main pipeline):
  * feature engineering uses ONLY sensor columns + documented dataset physics
    (HDF: speed<1380 & dT<8.6 | PWF: power out of [3500,9000] | OSF: wear*torque
    over type threshold 11000/12000/13000 | TWF ~ wear) — the five failure-flag
    columns stay banned;
  * model selection on TRAIN ONLY (5-fold x 3-seed OOF, seeds 42/2026/3050);
  * the test set is evaluated ONCE, for the OOF winner only
    (test evaluation #3, disclosed).

Result (2026-12-01): winner RF-PHYS, test AP 0.9158 [0.8625, 0.9575].
Artifacts -> reports/tables/ap97_oof_screening.csv, ap97_test_metrics.json
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import (ExtraTreesClassifier,
                              HistGradientBoostingClassifier,
                              RandomForestClassifier)
from sklearn.metrics import (average_precision_score, confusion_matrix,
                             precision_recall_curve, roc_auc_score)
from sklearn.model_selection import StratifiedKFold, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

import lightgbm as lgb

ROOT = Path(__file__).resolve().parents[1]
CSV = ROOT / "data/raw/601-ai4i+2020+predictive+maintenance+dataset/extracted/ai4i2020.csv"
OUT_T = ROOT / "reports/tables"
OUT_T.mkdir(parents=True, exist_ok=True)

df = pd.read_csv(CSV, encoding="utf-8-sig")
df.columns = [c.strip() for c in df.columns]
df["delta_t"] = df["Process temperature [K]"] - df["Air temperature [K]"]
df["power"] = df["Torque [Nm]"] * df["Rotational speed [rpm]"] * 2 * np.pi / 60

# --- physics-margin features (sensor-only, no flag columns) ---
df["hdf_speed_margin"] = 1380.0 - df["Rotational speed [rpm]"]      # >0 = inside HDF zone
df["hdf_dt_margin"] = 8.6 - df["delta_t"]                           # >0 = inside HDF zone
df["pwf_low_margin"] = 3500.0 - df["power"]                         # >0 = under-power
df["pwf_high_margin"] = df["power"] - 9000.0                        # >0 = over-power
df["osf_wear_torque"] = df["Tool wear [min]"] * df["Torque [Nm]"]
_thr = df["Type"].map({"L": 11000.0, "M": 12000.0, "H": 13000.0})
df["osf_ratio"] = df["osf_wear_torque"] / _thr                      # >1 = overstrain

BASE_NUM = ["Air temperature [K]", "Process temperature [K]", "Rotational speed [rpm]",
            "Torque [Nm]", "Tool wear [min]", "delta_t", "power"]
PHYS_NUM = BASE_NUM + ["hdf_speed_margin", "hdf_dt_margin", "pwf_low_margin",
                       "pwf_high_margin", "osf_wear_torque", "osf_ratio"]
CAT = ["Type"]

X = df[PHYS_NUM + CAT]
y = df["Machine failure"]
X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.3, stratify=y, random_state=42)
print(f"train {len(X_tr)} rows ({y_tr.sum()} pos) | test LOCKED until final eval")

def pre_for(feats):
    return ColumnTransformer([("num", "passthrough", feats),
                              ("cat", OneHotEncoder(handle_unknown="ignore"), CAT)])

CONFIGS = {
    "RF-BASE (参考)": (BASE_NUM, Pipeline([("pre", pre_for(BASE_NUM)),
        ("clf", RandomForestClassifier(n_estimators=300, random_state=42, n_jobs=-1))])),
    "RF-PHYS": (PHYS_NUM, Pipeline([("pre", pre_for(PHYS_NUM)),
        ("clf", RandomForestClassifier(n_estimators=300, random_state=42, n_jobs=-1))])),
    "ExtraTrees-PHYS": (PHYS_NUM, Pipeline([("pre", pre_for(PHYS_NUM)),
        ("clf", ExtraTreesClassifier(n_estimators=300, random_state=42, n_jobs=-1))])),
    "HistGB-PHYS": (PHYS_NUM, Pipeline([("pre", pre_for(PHYS_NUM)),
        ("clf", HistGradientBoostingClassifier(random_state=42))])),
    "LGBM-BASE": (BASE_NUM, Pipeline([("pre", pre_for(BASE_NUM)),
        ("clf", lgb.LGBMClassifier(n_estimators=500, learning_rate=0.05,
                                   random_state=42, verbose=-1, n_jobs=-1))])),
    "LGBM-PHYS": (PHYS_NUM, Pipeline([("pre", pre_for(PHYS_NUM)),
        ("clf", lgb.LGBMClassifier(n_estimators=500, learning_rate=0.05,
                                   random_state=42, verbose=-1, n_jobs=-1))])),
    "LGBM-PHYS-tuned": (PHYS_NUM, Pipeline([("pre", pre_for(PHYS_NUM)),
        ("clf", lgb.LGBMClassifier(n_estimators=800, learning_rate=0.03, num_leaves=63,
                                   min_child_samples=20, subsample=0.8, colsample_bytree=0.8,
                                   random_state=42, verbose=-1, n_jobs=-1))])),
}

rows, oof_store = [], {}
for name, (feats, pipe) in CONFIGS.items():
    cols = feats + CAT
    oof = np.zeros(len(X_tr))
    aps = []
    for seed in [42, 2026, 3050]:
        skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)
        for tr_idx, va_idx in skf.split(X_tr[cols], y_tr):
            pipe.fit(X_tr[cols].iloc[tr_idx], y_tr.iloc[tr_idx])
            s = pipe.predict_proba(X_tr[cols].iloc[va_idx])[:, 1]
            oof[va_idx] += s / 3.0
            aps.append(average_precision_score(y_tr.iloc[va_idx], s))
    pooled = average_precision_score(y_tr, oof)
    rows.append({"config": name, "oof_ap_mean": round(np.mean(aps), 4),
                 "oof_ap_std": round(np.std(aps), 4), "oof_ap_pooled": round(pooled, 4)})
    oof_store[name] = (pipe, cols, oof, pooled)
    print(f"{name:18s}  OOF AP = {np.mean(aps):.4f} ± {np.std(aps):.4f}   (pooled {pooled:.4f})")

screen = pd.DataFrame(rows).sort_values("oof_ap_pooled", ascending=False)
screen.to_csv(OUT_T / "ap97_oof_screening.csv", index=False)
print("\n=== OOF ranking ===")
print(screen.to_string(index=False))

# --- winner: ONE disclosed test evaluation (#3) ---
winner = screen.iloc[0]["config"]
pipe, cols, oof, pooled = oof_store[winner]
prec, rec, thr = precision_recall_curve(y_tr, oof)
f1 = 2 * prec * rec / (prec + rec + 1e-12)
THRESH = float(thr[int(np.argmax(f1[:-1]))])

pipe.fit(X_tr[cols], y_tr)
s_te = pipe.predict_proba(X_te[cols])[:, 1]
ap = average_precision_score(y_te, s_te)
roc = roc_auc_score(y_te, s_te)

rng = np.random.default_rng(42)
yt = y_te.to_numpy()
boots = []
for _ in range(2000):
    b = rng.choice(np.arange(len(yt)), size=len(yt), replace=True)
    if yt[b].sum() == 0:
        continue
    boots.append(average_precision_score(yt[b], s_te[b]))
ci = np.percentile(boots, [2.5, 97.5])

pred = (s_te >= THRESH).astype(int)
tn, fp, fn, tp = confusion_matrix(yt, pred).ravel()

metrics = {
    "winner": winner,
    "test_evaluation_number": 3,
    "previous_evaluations": ["CART C7 AP 0.6634", "RF AP 0.9015 [0.8481, 0.9466]"],
    "oof_ap_pooled": round(float(pooled), 4),
    "threshold_f1max": round(THRESH, 4),
    "test_ap": round(float(ap), 4),
    "test_ap_ci95": [round(float(ci[0]), 4), round(float(ci[1]), 4)],
    "test_roc_auc": round(float(roc), 4),
    "confusion_at_f1max": {"tp": int(tp), "fp": int(fp), "fn": int(fn), "tn": int(tn),
                           "precision": round(tp / max(tp + fp, 1), 4),
                           "recall": round(tp / max(tp + fn, 1), 4)},
    "screening": rows,
}
(OUT_T / "ap97_test_metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False),
                                              encoding="utf-8")
print(f"\nWINNER: {winner}")
print(f"test AP = {ap:.4f} [{ci[0]:.4f}, {ci[1]:.4f}]   ROC-AUC = {roc:.4f}")
print(f"threshold {THRESH:.4f}: TP={tp} FP={fp} FN={fn} TN={tn}")
