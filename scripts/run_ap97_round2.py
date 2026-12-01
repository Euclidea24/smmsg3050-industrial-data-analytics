"""AP push round 2 — diagnose the gap + ensemble/tuning attempt (OOF gate).

Part A (post-hoc diagnosis of eval #3, RF-PHYS): refit the exact winner,
save test scores, and break positives down by failure-mode flag vs. score rank.
Flags are used for DIAGNOSIS ONLY, never as features.

Part B (train-only OOF): soft-vote ensembles + tuned RF.
A further test evaluation (#4) is only justified if OOF improves >= +0.01
pooled AP over RF-PHYS (0.9004). Result: best ensemble +0.002 -> gate not met,
test stays locked.

Artifacts -> reports/tables/ap97_test_scores_rf_phys.csv, ap97_round2_oof.csv
"""
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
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

BASE_NUM = ["Air temperature [K]", "Process temperature [K]", "Rotational speed [rpm]",
            "Torque [Nm]", "Tool wear [min]", "delta_t", "power"]
PHYS_NUM = BASE_NUM + ["hdf_speed_margin", "hdf_dt_margin", "pwf_low_margin",
                       "pwf_high_margin", "osf_wear_torque", "osf_ratio"]
CAT = ["Type"]
COLS = PHYS_NUM + CAT

X = df[COLS]
y = df["Machine failure"]
X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.3, stratify=y, random_state=42)

pre = ColumnTransformer([("num", "passthrough", PHYS_NUM),
                         ("cat", OneHotEncoder(handle_unknown="ignore"), CAT)])

def make(name):
    if name == "rf":
        return Pipeline([("pre", pre), ("clf", RandomForestClassifier(
            n_estimators=300, random_state=42, n_jobs=-1))])
    if name == "rf_tuned":
        return Pipeline([("pre", pre), ("clf", RandomForestClassifier(
            n_estimators=600, max_features=0.3, min_samples_leaf=2,
            random_state=42, n_jobs=-1))])
    if name == "hgb":
        return Pipeline([("pre", pre), ("clf", HistGradientBoostingClassifier(
            random_state=42))])
    if name == "lgbm_tuned":
        return Pipeline([("pre", pre), ("clf", lgb.LGBMClassifier(
            n_estimators=800, learning_rate=0.03, num_leaves=63,
            min_child_samples=20, subsample=0.8, colsample_bytree=0.8,
            random_state=42, verbose=-1, n_jobs=-1))])

# ---------- Part A: diagnosis of the round-1 winner ----------
rf = make("rf").fit(X_tr, y_tr)
s_te = rf.predict_proba(X_te)[:, 1]
score_df = df.loc[X_te.index, ["TWF", "HDF", "PWF", "OSF", "RNF"]].copy()
score_df["y"] = y_te.to_numpy()
score_df["score"] = s_te
score_df["rank_pct"] = pd.Series(s_te, index=X_te.index).rank(pct=True).to_numpy()
score_df.to_csv(OUT_T / "ap97_test_scores_rf_phys.csv", index=True)

pos = score_df[score_df["y"] == 1]
FLAGS = ["TWF", "HDF", "PWF", "OSF", "RNF"]

def flag_name(r):
    fs = [f for f in FLAGS if r[f] == 1]
    return "+".join(fs) if fs else "NO_FLAG"

pos_modes = pos.apply(flag_name, axis=1)
print("=== positives by failure mode: score percentile summary ===")
print(f"{'mode':10s} {'n':>3s} {'median_rank_pct':>15s} {'n_below_50pct':>13s}")
for mode in FLAGS + ["NO_FLAG"]:
    if mode == "NO_FLAG":
        sel = pos[pos_modes == "NO_FLAG"]
    else:
        sel = pos[pos_modes.apply(lambda s, m=mode: m in s.split("+"))]
    if len(sel) == 0:
        print(f"{mode:10s} {0:3d}")
        continue
    print(f"{mode:10s} {len(sel):3d} {sel['rank_pct'].median():15.3f} "
          f"{int((sel['rank_pct'] < 0.5).sum()):13d}")

worst = pos.sort_values("score").head(15)
print("\n=== 15 lowest-scored positives (diagnosis) ===")
print(worst[FLAGS + ["score", "rank_pct"]].to_string())

# ---------- Part B: OOF-only attempts ----------
CANDIDATES = {
    "RF-PHYS (round1 winner)": ["rf"],
    "RF-tuned-PHYS": ["rf_tuned"],
    "ens(RF+LGBM)": ["rf", "lgbm_tuned"],
    "ens(RF+LGBM+HistGB)": ["rf", "lgbm_tuned", "hgb"],
}
rows = []
for cname, members in CANDIDATES.items():
    oof = np.zeros(len(X_tr))
    aps = []
    for seed in [42, 2026, 3050]:
        skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)
        for tr_idx, va_idx in skf.split(X_tr, y_tr):
            s = np.zeros(len(va_idx))
            for mname in members:
                m = make(mname).fit(X_tr.iloc[tr_idx], y_tr.iloc[tr_idx])
                s += m.predict_proba(X_tr.iloc[va_idx])[:, 1] / len(members)
            oof[va_idx] += s / 3.0
            aps.append(average_precision_score(y_tr.iloc[va_idx], s))
    pooled = average_precision_score(y_tr, oof)
    rows.append({"candidate": cname, "oof_ap_mean": round(np.mean(aps), 4),
                 "oof_ap_std": round(np.std(aps), 4), "oof_ap_pooled": round(pooled, 4)})
    print(f"{cname:26s}  OOF AP = {np.mean(aps):.4f} ± {np.std(aps):.4f}  (pooled {pooled:.4f})")

res = pd.DataFrame(rows).sort_values("oof_ap_pooled", ascending=False)
res.to_csv(OUT_T / "ap97_round2_oof.csv", index=False)
print("\n=== round-2 OOF ranking (gate for test eval #4: +0.01 over 0.9004) ===")
print(res.to_string(index=False))
