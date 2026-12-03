"""Feature EXTRACTION ablation — what the act of computing new columns is worth.

Scope of this file
------------------
The question after the presentation was: measure, after the iteration, the effect
of *feature extraction* on the final score. That is a different question from
"does reading the documented thresholds help", and the two are kept apart here:

  Part A — extraction forms.  Every derived column below is arithmetic on
           columns of the csv: no documented threshold appears anywhere.
               delta_t        = process - air temperature
               power          = torque * 2*pi*rpm/60
               wear_torque    = tool wear * torque
               torque_per_rpm = torque / rpm
               log_wear       = log(1 + tool wear)
           Each is added on its own to the raw sensor set, so its delta answers
           "what does THIS extraction buy?".

  Part B — combinations.  The reported model (+delta_t, +power) and all five
           forms together.

  Part C — not extraction.  The six documented margins, kept as one labelled
           rung because the presentation quoted +0.014 from them. Their
           constants (8.6 / 1380 / 3500 / 9000 / 11000-12000-13000) are read out
           of the paper — a different act from extracting a column, and
           inadmissible as model inputs under our policy.

  Part D — drop-one on the reported model, to expose redundancy.

Protocol: stratified 70/30 (random_state 42); 5 folds x 3 seeds on the 7,000
training rows; every rung fitted on the same folds in the same order, so deltas
are paired; paired-bootstrap 95% CI and P(delta > 0). The test set is not touched
unless --test is passed, in which case exactly one evaluation is spent, on the
reported model and nothing else.

Artifacts -> reports/tables/ap100_extraction.csv, ap100_extraction_dropone.csv,
             ap100_extraction.json
"""
from __future__ import annotations

import inspect
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (average_precision_score, confusion_matrix,
                             precision_recall_curve, roc_auc_score)
from sklearn.model_selection import StratifiedKFold, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

ROOT = Path(__file__).resolve().parents[1]
CSV = ROOT / "data/raw/601-ai4i+2020+predictive+maintenance+dataset/extracted/ai4i2020.csv"
OUT_T = ROOT / "reports/tables"
OUT_T.mkdir(parents=True, exist_ok=True)

SEEDS = (42, 2026, 3050)
N_SPLITS = 5
DOCUMENTED_THRESHOLDS = ("8.6", "1380", "3500", "9000", "11000", "12000", "13000")
BANNED_COLUMNS = ("TWF", "HDF", "PWF", "OSF", "RNF", "Machine failure")

RAW5 = ["Air temperature [K]", "Process temperature [K]",
        "Rotational speed [rpm]", "Torque [Nm]", "Tool wear [min]"]
CAT = ["Type"]
E6 = ["delta_t", "power"]
MARGIN6 = ["hdf_speed_margin", "hdf_dt_margin", "pwf_low_margin",
           "pwf_high_margin", "osf_wear_torque", "osf_ratio"]


def build_extractions(df: pd.DataFrame) -> pd.DataFrame:
    """Admissible derivations: arithmetic on existing columns, no threshold."""
    out = df.copy()
    out["delta_t"] = out["Process temperature [K]"] - out["Air temperature [K]"]
    out["power"] = out["Torque [Nm]"] * out["Rotational speed [rpm]"] * 2 * np.pi / 60
    out["wear_torque"] = out["Tool wear [min]"] * out["Torque [Nm]"]
    out["torque_per_rpm"] = out["Torque [Nm]"] / out["Rotational speed [rpm]"]
    out["log_wear"] = np.log1p(out["Tool wear [min]"])
    return out


def build_documented_margins(df: pd.DataFrame, lim: pd.Series) -> pd.DataFrame:
    """Part C only. Every constant here is a label-generating threshold."""
    out = df.copy()
    out["hdf_speed_margin"] = 1380 - out["Rotational speed [rpm]"]
    out["hdf_dt_margin"] = 8.6 - out["delta_t"]
    out["pwf_low_margin"] = 3500 - out["power"]
    out["pwf_high_margin"] = out["power"] - 9000
    out["osf_wear_torque"] = out["wear_torque"]
    out["osf_ratio"] = out["wear_torque"] / lim
    return out


def assert_no_documented_constant() -> None:
    src = inspect.getsource(build_extractions)
    leaked = [c for c in DOCUMENTED_THRESHOLDS if c in src]
    if leaked:
        raise SystemExit(f"REFUSING TO RUN: documented thresholds found in "
                         f"build_extractions(): {leaked}")
    print("[guard] build_extractions() contains no documented failure threshold: OK")


assert_no_documented_constant()

# ----------------------------------------------------------------------- data
df = pd.read_csv(CSV, encoding="utf-8-sig")
df.columns = [c.strip() for c in df.columns]
df = build_extractions(df)
LIM = df["Type"].map({"L": 11000.0, "M": 12000.0, "H": 13000.0})
df = build_documented_margins(df, LIM)

for col in BANNED_COLUMNS:
    assert col not in RAW5 + E6 + MARGIN6 + CAT, f"banned column in features: {col}"

Y = df["Machine failure"].to_numpy()
IDX_TR, IDX_TE = train_test_split(np.arange(len(df)), test_size=0.3,
                                  stratify=Y, random_state=42)
print(f"train {len(IDX_TR)} rows ({Y[IDX_TR].sum()} pos) | test {len(IDX_TE)} rows "
      f"({Y[IDX_TE].sum()} pos) LOCKED")

EXTRACT = [
    ("E0 raw", [], "five sensor columns + one-hot Type; no extraction at all"),
    ("E1 +delta_t", ["delta_t"], "difference of two columns"),
    ("E2 +power", ["power"], "product of two columns, converted to watts"),
    ("E3 +wear_torque", ["wear_torque"], "product of two columns"),
    ("E4 +torque_per_rpm", ["torque_per_rpm"], "ratio of two columns"),
    ("E5 +log_wear", ["log_wear"], "monotone transform of one column"),
]
COMBOS = [
    ("E6 +delta_t+power", ["delta_t", "power"], "the model we report (RF-COLPAIR)"),
    ("E7 all five", ["delta_t", "power", "wear_torque", "torque_per_rpm", "log_wear"],
     "every extraction form together"),
]
NOT_EXTRACTION = [
    ("X1 +6 documented margins", ["delta_t", "power"] + MARGIN6,
     "NOT extraction: constants read from the paper; inadmissible"),
]


def make_pipe(num):
    pre = ColumnTransformer([("num", "passthrough", num),
                             ("cat", OneHotEncoder(handle_unknown="ignore"), CAT)])
    clf = RandomForestClassifier(n_estimators=300, random_state=42, n_jobs=-1)
    return Pipeline([("pre", pre), ("clf", clf)])


def oof(num):
    cols = num + CAT
    Xtr, ytr = df[cols].iloc[IDX_TR], Y[IDX_TR]
    scores = np.zeros(len(Xtr))
    aps = []
    for seed in SEEDS:
        skf = StratifiedKFold(n_splits=N_SPLITS, shuffle=True, random_state=seed)
        for tr_i, va_i in skf.split(Xtr, ytr):
            pipe = make_pipe(num).fit(Xtr.iloc[tr_i], ytr[tr_i])
            s = pipe.predict_proba(Xtr.iloc[va_i])[:, 1]
            scores[va_i] += s / len(SEEDS)
            aps.append(float(average_precision_score(ytr[va_i], s)))
    return scores, aps


def boot(d, n=5000, seed=7):
    rng = np.random.default_rng(seed)
    bs = np.array([d[rng.integers(0, len(d), len(d))].mean() for _ in range(n)])
    return (float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5)),
            float((bs > 0).mean()))


def run_block(title, block, base_aps=None, base_pooled=None):
    print(f"\n=== {title} ===")
    out = []
    for name, num, note in block:
        scores, aps = oof(num)
        pooled = float(average_precision_score(Y[IDX_TR], scores))
        rec = {"rung": name, "extraction": note, "n_cols": len(num) + len(CAT),
               "oof_ap_mean": round(float(np.mean(aps)), 4),
               "oof_ap_sd": round(float(np.std(aps, ddof=1)), 4),
               "pooled": round(pooled, 4)}
        if base_aps is None:
            rec.update({"delta_vs_raw": 0.0, "ci95": [0.0, 0.0], "p_pos": None})
        else:
            lo, hi, p = boot(np.array(aps) - np.array(base_aps))
            rec.update({"delta_vs_raw": round(pooled - base_pooled, 4),
                        "ci95": [round(lo, 4), round(hi, 4)], "p_pos": round(p, 3)})
        out.append(rec)
        pv = "-" if rec["p_pos"] is None else "%.2f" % rec["p_pos"]
        print("  %-22s cols=%2d  pooled %.4f  delta %+.4f  CI [%+.3f, %+.3f]  P=%s"
              % (name, rec["n_cols"], pooled, rec["delta_vs_raw"],
                 rec["ci95"][0], rec["ci95"][1], pv))
        if base_aps is None:
            base_aps, base_pooled = aps, pooled
    return out, base_aps, base_pooled


rows_a, base_aps, base_pooled = run_block(
    "A. extraction forms, each added to the raw set", EXTRACT)
rows_b, _, _ = run_block("B. combinations", COMBOS, base_aps, base_pooled)
rows_c, _, _ = run_block("C. not extraction (kept only for the record)",
                         NOT_EXTRACTION, base_aps, base_pooled)

# ------------------------------------------------------------------ drop-one
print("\n=== D. drop-one from the reported model (E6) ===")
e6_scores, e6_aps = oof(E6)
e6_pooled = float(average_precision_score(Y[IDX_TR], e6_scores))
drops = []
for f in RAW5 + E6:
    sub = [g for g in RAW5 + E6 if g != f]
    s_scores, s_aps = oof(sub)
    pooled = float(average_precision_score(Y[IDX_TR], s_scores))
    lo, hi, p = boot(np.array(e6_aps) - np.array(s_aps))
    drops.append({"removed": f, "pooled": round(pooled, 4),
                  "cost": round(e6_pooled - pooled, 4),
                  "ci95": [round(lo, 4), round(hi, 4)], "p_cost_positive": round(p, 3)})
    print("  minus %-26s pooled %.4f  costs %+.4f [%+.4f, %+.4f]  P=%.2f"
          % (f, pooled, drops[-1]["cost"], lo, hi, p))

# ------------------------------------------------------------- optional test
TEST = None
if "--test" in sys.argv:
    print("\n=== E. ONE disclosed test evaluation (E6 only) ===")
    cols = E6 + CAT
    pipe = make_pipe(E6).fit(df[cols].iloc[IDX_TR], Y[IDX_TR])
    s_te = pipe.predict_proba(df[cols].iloc[IDX_TE])[:, 1]
    y_te = Y[IDX_TE]
    prec, rec, thr = precision_recall_curve(Y[IDX_TR], e6_scores)
    f1 = 2 * prec * rec / (prec + rec + 1e-12)
    T = float(thr[int(np.argmax(f1[:-1]))])
    ap_te = float(average_precision_score(y_te, s_te))
    pred = (s_te >= T).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_te, pred).ravel()
    TEST = {"test_ap": round(ap_te, 4),
            "test_roc_auc": round(float(roc_auc_score(y_te, s_te)), 4),
            "threshold_from_oof": round(T, 4),
            "confusion": {"tp": int(tp), "fp": int(fp), "fn": int(fn), "tn": int(tn)},
            "precision": round(tp / max(tp + fp, 1), 4),
            "recall": round(tp / max(tp + fn, 1), 4)}
    print("  test AP %.4f  ROC-AUC %.4f  thr %.4f  TP%d FP%d FN%d TN%d"
          % (ap_te, TEST["test_roc_auc"], T, tp, fp, fn, tn))

# ---------------------------------------------------------------------- save
allrows = rows_a + rows_b + rows_c
pd.DataFrame(allrows)[["rung", "n_cols", "oof_ap_mean", "oof_ap_sd", "pooled",
                       "delta_vs_raw", "ci95", "p_pos", "extraction"]].to_csv(
    OUT_T / "ap100_extraction.csv", index=False)
pd.DataFrame(drops).to_csv(OUT_T / "ap100_extraction_dropone.csv", index=False)
(OUT_T / "ap100_extraction.json").write_text(json.dumps(
    {"protocol": {"split": "stratified 70/30, random_state=42",
                  "oof": "5 folds x 3 seeds (42/2026/3050) on TRAIN",
                  "test_touched": TEST is not None,
                  "deltas": "paired vs the E0 raw rung, same folds and seeds"},
     "extraction_forms": rows_a, "combinations": rows_b,
     "not_extraction": rows_c, "drop_one": drops, "test": TEST},
    indent=2, ensure_ascii=False), encoding="utf-8")
print("\nwrote reports/tables/ap100_extraction*.csv/.json")
