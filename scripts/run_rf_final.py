"""Final Random Forest evaluation for AI4I — second (disclosed) test-set use.

Protocol (mirrors the main pipeline, configs/ai4i_matrix.yaml):
  1. same stratified 70/30 split (seed 42); test set stays locked until step 4
  2. 5-fold x 3-seed OOF on train; threshold = F1-max on pooled OOF (frozen)
  3. final RF (n=300, seed 42) fitted on all 7000 train rows
  4. ONE new test evaluation: AP + bootstrap 95% CI (2000x) + ROC-AUC + confusion
  5. permutation importance on test (5 repeats, AP); missed-failure profile

Model selection evidence: scripts/stronger_models_check.py (OOF only).
Artifacts -> reports/tables/rf_*.{json,csv}, figures/rf_*.png
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.inspection import permutation_importance
from sklearn.metrics import (average_precision_score, confusion_matrix,
                             precision_recall_curve, roc_auc_score)
from sklearn.model_selection import StratifiedKFold, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

ROOT = Path(__file__).resolve().parents[1]
CSV = ROOT / "data/raw/601-ai4i+2020+predictive+maintenance+dataset/extracted/ai4i2020.csv"
OUT_T = ROOT / "reports/tables"
OUT_F = ROOT / "figures"
OUT_T.mkdir(parents=True, exist_ok=True)
OUT_F.mkdir(parents=True, exist_ok=True)

df = pd.read_csv(CSV, encoding="utf-8-sig")
df.columns = [c.strip() for c in df.columns]
df["delta_t"] = df["Process temperature [K]"] - df["Air temperature [K]"]
df["power"] = df["Torque [Nm]"] * df["Rotational speed [rpm]"] * 2 * np.pi / 60
NUM = ["Air temperature [K]", "Process temperature [K]", "Rotational speed [rpm]",
       "Torque [Nm]", "Tool wear [min]", "delta_t", "power"]
CAT = ["Type"]
X, y = df[NUM + CAT], df["Machine failure"]
X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.3, stratify=y, random_state=42)

pre = ColumnTransformer([("num", "passthrough", NUM),
                         ("cat", OneHotEncoder(handle_unknown="ignore"), CAT)])

def make_rf():
    return Pipeline([("pre", pre), ("clf", RandomForestClassifier(
        n_estimators=300, random_state=42, n_jobs=-1))])

# --- OOF: per-sample score = mean over 3 seeds of the fold prediction ---
oof = np.zeros(len(X_tr))
for seed in [42, 2026, 3050]:
    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)
    for tr_idx, va_idx in skf.split(X_tr, y_tr):
        m = make_rf().fit(X_tr.iloc[tr_idx], y_tr.iloc[tr_idx])
        oof[va_idx] += m.predict_proba(X_tr.iloc[va_idx])[:, 1] / 3.0
oof_ap = average_precision_score(y_tr, oof)

prec, rec, thr = precision_recall_curve(y_tr, oof)
f1 = 2 * prec * rec / (prec + rec + 1e-12)
best = int(np.argmax(f1[:-1]))          # last (prec=1, rec=0) pair has no threshold
THRESH = float(thr[best])
# recall-floor 0.80 alternative: highest precision among thresholds with recall >= .80
ok = np.where(rec[:-1] >= 0.80)[0]
alt = ok[np.argmax(prec[:-1][ok])]
THRESH_ALT = float(thr[alt])

# --- final model + single test evaluation ---
final = make_rf().fit(X_tr, y_tr)
s_te = final.predict_proba(X_te)[:, 1]
ap = average_precision_score(y_te, s_te)
roc = roc_auc_score(y_te, s_te)

rng = np.random.default_rng(42)
idx = np.arange(len(y_te))
boots = []
yt = y_te.to_numpy()
for _ in range(2000):
    b = rng.choice(idx, size=len(idx), replace=True)
    if yt[b].sum() == 0:
        continue
    boots.append(average_precision_score(yt[b], s_te[b]))
ci = np.percentile(boots, [2.5, 97.5])

pred = (s_te >= THRESH).astype(int)
tn, fp, fn, tp = confusion_matrix(yt, pred).ravel()
pred_alt = (s_te >= THRESH_ALT).astype(int)
tn2, fp2, fn2, tp2 = confusion_matrix(yt, pred_alt).ravel()

imp = permutation_importance(final, X_te, y_te, n_repeats=5, random_state=42,
                             scoring="average_precision", n_jobs=-1)
imp_df = pd.DataFrame({"feature": NUM + CAT,
                       "mean": imp.importances_mean, "std": imp.importances_std})
imp_df = imp_df.sort_values("mean", ascending=False)

# missed-failure profile
miss = df.loc[X_te.index[(pred == 0) & (yt == 1)]]
prof = {"n_miss": int(fn),
        "miss_wear_median": float(miss["Tool wear [min]"].median()),
        "miss_power_median": float(miss["power"].median()),
        "miss_torque_median": float(miss["Torque [Nm]"].median()),
        "miss_speed_median": float(miss["Rotational speed [rpm]"].median()),
        "all_torque_median": float(df["Torque [Nm]"].median()),
        "all_power_median": float(df["power"].median())}

metrics = {
    "model": "RandomForestClassifier(n_estimators=300, random_state=42)",
    "test_evaluation_number": 2,
    "previous_evaluation": "CART C7, AP 0.6634 [0.5795, 0.7407]",
    "oof_ap_pooled": round(float(oof_ap), 4),
    "threshold_f1max": round(THRESH, 4),
    "threshold_recall80": round(THRESH_ALT, 4),
    "test_ap": round(float(ap), 4),
    "test_ap_ci95": [round(float(ci[0]), 4), round(float(ci[1]), 4)],
    "test_roc_auc": round(float(roc), 4),
    "confusion_at_f1max": {"tp": int(tp), "fp": int(fp), "fn": int(fn), "tn": int(tn),
                           "precision": round(tp / max(tp + fp, 1), 4),
                           "recall": round(tp / max(tp + fn, 1), 4)},
    "confusion_at_recall80": {"tp": int(tp2), "fp": int(fp2), "fn": int(fn2), "tn": int(tn2),
                              "precision": round(tp2 / max(tp2 + fp2, 1), 4),
                              "recall": round(tp2 / max(tp2 + fn2, 1), 4)},
    "importance": imp_df.round(4).to_dict("records"),
    "miss_profile": prof,
}
(OUT_T / "rf_test_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")

# --- figures ---
fig, ax = plt.subplots(figsize=(5.4, 4.6))
pt, rt, _ = precision_recall_curve(yt, s_te)
ax.plot(rt, pt, color="#C0532B", lw=2, label=f"RF  AP = {ap:.4f}")
ax.axhline(yt.mean(), ls="--", color="#857F71", lw=1, label=f"baseline {yt.mean():.3f}")
ax.set_xlabel("Recall"); ax.set_ylabel("Precision"); ax.legend()
fig.savefig(OUT_F / "rf_pr_curve.png", bbox_inches="tight", dpi=140); plt.close(fig)

fig, ax = plt.subplots(figsize=(4.8, 4.2))
cm = np.array([[tn, fp], [fn, tp]])
im = ax.imshow(cm, cmap="Oranges")
for (i, j), v in np.ndenumerate(cm):
    ax.text(j, i, str(v), ha="center", va="center", fontsize=16,
            color="white" if v > cm.max() / 2 else "#262B30")
ax.set_xticks([0, 1], ["pred normal", "pred failure"])
ax.set_yticks([0, 1], ["actual normal", "actual failure"])
ax.set_title(f"Confusion matrix @ {THRESH:.3f}")
fig.savefig(OUT_F / "rf_confusion_matrix.png", bbox_inches="tight", dpi=140); plt.close(fig)

imp_df.to_csv(OUT_T / "rf_importance.csv", index=False)
print(json.dumps(metrics, indent=2))
