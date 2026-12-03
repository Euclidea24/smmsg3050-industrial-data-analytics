"""AP push round 3 — rule-determinism audit + causal wear-sequence features + stacking.

Everything here is TRAIN-ONLY (OOF). The test set is NOT touched in this script.

Part A: determinism audit of the documented physics zones (train rows only).
        Result (2026-12-01): HDF/PWF/OSF zones are 100% positive (deterministic
        rules); the wear>=200 TWF window holds only 15.5% positives (stochastic).
        => ~91% of failures are rule-deterministic, ~9% stochastic: the
        leakage-free AP ceiling is ~0.92, and RF-PHYS (0.9158) sits on it.
Part B: past-only wear-sequence features (UDI order, no future peeking).
Part C: stacking — logistic meta-learner on base-model OOF probabilities.

Artifacts -> reports/tables/ap97_round3_oof.csv
"""
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.model_selection import StratifiedKFold, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

import lightgbm as lgb

ROOT = Path(__file__).resolve().parents[1]
CSV = ROOT / "data/raw/601-ai4i+2020+predictive+maintenance+dataset/extracted/ai4i2020.csv"
OUT_T = ROOT / "reports/tables"

df = pd.read_csv(CSV, encoding="utf-8-sig")
df.columns = [c.strip() for c in df.columns]
df["delta_t"] = df["Process temperature [K]"] - df["Air temperature [K]"]
df["power"] = df["Torque [Nm]"] * df["Rotational speed [rpm]"] * 2 * np.pi / 60
df["hdf_speed_margin"] = 1380.0 - df["Rotational speed [rpm]"]
df["hdf_dt_margin"] = 8.6 - df["delta_t"]
df["pwf_low_margin"] = 3500.0 - df["power"]
df["pwf_high_margin"] = df["power"] - 9000.0
df["osf_wear_torque"] = df["Tool wear [min]"] * df["Torque [Nm]"]
_thr = df["Type"].map({"L": 11000.0, "M": 12000.0, "H": 13000.0})
df["osf_ratio"] = df["osf_wear_torque"] / _thr

# past-only wear-sequence features (row order = UDI, no future information)
wear = df["Tool wear [min]"]
df["wear_diff"] = wear.diff().fillna(0.0).clip(lower=0.0)   # negative = reset -> clip
df["rows_since_reset"] = (~(wear.diff().fillna(0) < 0)).astype(int).groupby(
    (wear.diff().fillna(0) < 0).cumsum()).cumcount()

y = df["Machine failure"]
idx_tr, idx_te = train_test_split(df.index, test_size=0.3, stratify=y, random_state=42)
tr = df.loc[idx_tr]
y_tr = y.loc[idx_tr]

print("=== Part A: physics-zone determinism audit (TRAIN only) ===")
zones = {
    "HDF zone (speed<1380 & dT<8.6)": (tr["hdf_speed_margin"] > 0) & (tr["hdf_dt_margin"] > 0),
    "PWF zone (power<3500 or >9000)": (tr["pwf_low_margin"] > 0) | (tr["pwf_high_margin"] > 0),
    "OSF zone (wear*torque > thr)": tr["osf_ratio"] > 1,
    "wear>=200 (TWF window)": tr["Tool wear [min]"] >= 200,
}
for name, z in zones.items():
    n_in, pos_in = int(z.sum()), int(y_tr[z].sum())
    pos_out = int(y_tr[~z].sum())
    print(f"{name:32s}  in-zone: {n_in:5d} rows, {pos_in:3d} pos "
          f"({pos_in/max(n_in,1):.1%}) | outside: {pos_out:3d} pos")

print("\n=== Part B/C: OOF screening (train only) ===")
BASE_NUM = ["Air temperature [K]", "Process temperature [K]", "Rotational speed [rpm]",
            "Torque [Nm]", "Tool wear [min]", "delta_t", "power"]
PHYS_NUM = BASE_NUM + ["hdf_speed_margin", "hdf_dt_margin", "pwf_low_margin",
                       "pwf_high_margin", "osf_wear_torque", "osf_ratio"]
SEQ_NUM = PHYS_NUM + ["wear_diff", "rows_since_reset"]
CAT = ["Type"]

X_tr = df.loc[idx_tr]

def pre_for(feats):
    return ColumnTransformer([("num", "passthrough", feats),
                              ("cat", OneHotEncoder(handle_unknown="ignore"), CAT)])

def make(name, feats):
    if name == "rf":
        return Pipeline([("pre", pre_for(feats)), ("clf", RandomForestClassifier(
            n_estimators=300, random_state=42, n_jobs=-1))])
    if name == "hgb":
        return Pipeline([("pre", pre_for(feats)), ("clf", HistGradientBoostingClassifier(
            random_state=42))])
    if name == "lgbm":
        return Pipeline([("pre", pre_for(feats)), ("clf", lgb.LGBMClassifier(
            n_estimators=800, learning_rate=0.03, num_leaves=63, min_child_samples=20,
            subsample=0.8, colsample_bytree=0.8, random_state=42, verbose=-1, n_jobs=-1))])

def oof_predict(mname, feats, return_oof=False):
    cols = feats + CAT
    oof = np.zeros(len(X_tr))
    aps = []
    for seed in [42, 2026, 3050]:
        skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)
        for ti, vi in skf.split(X_tr[cols], y_tr):
            m = make(mname, feats).fit(X_tr[cols].iloc[ti], y_tr.iloc[ti])
            s = m.predict_proba(X_tr[cols].iloc[vi])[:, 1]
            oof[vi] += s / 3.0
            aps.append(average_precision_score(y_tr.iloc[vi], s))
    pooled = average_precision_score(y_tr, oof)
    if return_oof:
        return np.mean(aps), np.std(aps), pooled, oof
    return np.mean(aps), np.std(aps), pooled

results = []
m, s, p = oof_predict("rf", SEQ_NUM)
results.append(("RF-PHYS+SEQ", m, s, p)); print(f"RF-PHYS+SEQ          OOF AP = {m:.4f} ± {s:.4f}  (pooled {p:.4f})")
m, s, p = oof_predict("lgbm", SEQ_NUM)
results.append(("LGBM-PHYS+SEQ", m, s, p)); print(f"LGBM-PHYS+SEQ        OOF AP = {m:.4f} ± {s:.4f}  (pooled {p:.4f})")

base_oofs = {}
for mname in ["rf", "lgbm", "hgb"]:
    m, s, p, oof = oof_predict(mname, PHYS_NUM, return_oof=True)
    base_oofs[mname] = oof
    results.append((f"base-{mname}-PHYS", m, s, p))
    print(f"base-{mname:6s}-PHYS      OOF AP = {m:.4f} ± {s:.4f}  (pooled {p:.4f})")

Z = np.column_stack([base_oofs[k] for k in ["rf", "lgbm", "hgb"]])
meta_oof = np.zeros(len(X_tr))
aps = []
for seed in [42, 2026, 3050]:
    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)
    for ti, vi in skf.split(Z, y_tr):
        meta = LogisticRegression(max_iter=2000).fit(Z[ti], y_tr.iloc[ti])
        s_meta = meta.predict_proba(Z[vi])[:, 1]
        meta_oof[vi] += s_meta / 3.0
        aps.append(average_precision_score(y_tr.iloc[vi], s_meta))
pooled_meta = average_precision_score(y_tr, meta_oof)
results.append(("stack(LR on rf+lgbm+hgb)", np.mean(aps), np.std(aps), pooled_meta))
print(f"stack(LR meta)         OOF AP = {np.mean(aps):.4f} ± {np.std(aps):.4f}  (pooled {pooled_meta:.4f})")

res = pd.DataFrame(results, columns=["candidate", "oof_ap_mean", "oof_ap_std", "oof_ap_pooled"])
res = res.sort_values("oof_ap_pooled", ascending=False)
res.to_csv(OUT_T / "ap97_round3_oof.csv", index=False)
print("\n=== round-3 ranking (reference: RF-PHYS pooled 0.9004) ===")
print(res.to_string(index=False))
gate = res.iloc[0]["oof_ap_pooled"]
print(f"\nGate for test eval #4: pooled OOF >= 0.9104 -> {'PASS' if gate >= 0.9104 else 'NOT MET, test stays locked'}")
