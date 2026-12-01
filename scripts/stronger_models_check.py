"""Stronger-model check for the AI4I project — OOF only, test set NOT touched.

Same protocol as the 8-cell matrix: stratified 70/30 split (seed 42),
5-fold x 3-seed OOF, metric = average precision.

Result (2026-12-01 run): RF 0.8706 ± 0.038 > HistGB 0.8504 ± 0.049
> CART C7 0.5817 → RF advanced to the final evaluation (scripts/run_rf_final.py).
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
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeClassifier

ROOT = Path(__file__).resolve().parents[1]
CSV = ROOT / "data/raw/601-ai4i+2020+predictive+maintenance+dataset/extracted/ai4i2020.csv"

df = pd.read_csv(CSV, encoding="utf-8-sig")
df.columns = [c.strip() for c in df.columns]
df["delta_t"] = df["Process temperature [K]"] - df["Air temperature [K]"]
df["power"] = df["Torque [Nm]"] * df["Rotational speed [rpm]"] * 2 * np.pi / 60

NUM = ["Air temperature [K]", "Process temperature [K]", "Rotational speed [rpm]",
       "Torque [Nm]", "Tool wear [min]", "delta_t", "power"]
CAT = ["Type"]
X = df[NUM + CAT]
y = df["Machine failure"]

X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.3, stratify=y, random_state=42)
print(f"train {len(X_tr)} rows ({y_tr.sum()} positives) | test LOCKED, untouched")

pre = ColumnTransformer([
    ("num", "passthrough", NUM),
    ("cat", OneHotEncoder(handle_unknown="ignore"), CAT),
])
pre_scaled = ColumnTransformer([
    ("num", StandardScaler(), NUM),
    ("cat", OneHotEncoder(handle_unknown="ignore"), CAT),
])

models = {
    "C7 决策树(原选)": Pipeline([("pre", pre), ("clf", DecisionTreeClassifier(
        criterion="gini", max_depth=4, min_samples_leaf=20, random_state=42))]),
    "LR(参照)": Pipeline([("pre", pre_scaled), ("clf", LogisticRegression(
        C=1.0, max_iter=2000, random_state=42))]),
    "随机森林": Pipeline([("pre", pre), ("clf", RandomForestClassifier(
        n_estimators=300, random_state=42, n_jobs=-1))]),
    "HistGB 梯度提升": Pipeline([("pre", pre), ("clf", HistGradientBoostingClassifier(
        random_state=42))]),
}

for name, pipe in models.items():
    oof = np.zeros(len(X_tr))
    aps = []
    for seed in [42, 2026, 3050]:
        skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)
        for tr_idx, va_idx in skf.split(X_tr, y_tr):
            pipe.fit(X_tr.iloc[tr_idx], y_tr.iloc[tr_idx])
            s = pipe.predict_proba(X_tr.iloc[va_idx])[:, 1]
            oof[va_idx] += s / 3.0  # 3 seeds averaged per sample
            aps.append(average_precision_score(y_tr.iloc[va_idx], s))
    pooled = average_precision_score(y_tr, oof)
    print(f"{name:16s}  OOF AP = {np.mean(aps):.4f} ± {np.std(aps):.4f}   (pooled {pooled:.4f})")
