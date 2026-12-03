"""AI4I 2020 主 pipeline 的可复用组件。

实现 docs/10-methods-plan.md §3 步骤 1-5 的共享逻辑：审计、泄漏隔离、
物理构特征、切分、预处理与模型构建。所有随机性来自配置中的种子。

注意：本模块只依赖 pandas / numpy / scikit-learn / PyYAML（见 requirements.txt）。
"""
from __future__ import annotations

import hashlib
import json

import numpy as np
import pandas as pd
import yaml
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, f1_score, precision_recall_curve
from sklearn.model_selection import StratifiedKFold, StratifiedShuffleSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeClassifier

# ---------------------------------------------------------------- 常量


def load_yaml(path):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_obj(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


# ---------------------------------------------------------------- 步骤 1-2：审计与泄漏隔离


def load_raw(csv_path, encoding="utf-8-sig"):
    return pd.read_csv(csv_path, encoding=encoding)


def audit(df, csv_path, expected=None):
    """数据审计：形状、缺失、标签计数、派生标志 OR 与原标签的不符行数。"""
    flags = ["TWF", "HDF", "PWF", "OSF", "RNF"]
    target = "Machine failure"
    flags_or = (df[flags].sum(axis=1) > 0).astype(int)
    result = {
        "file": str(csv_path),
        "file_sha256": sha256_file(csv_path),
        "n_rows": int(df.shape[0]),
        "n_cols": int(df.shape[1]),
        "columns": list(df.columns),
        "n_missing_cells": int(df.isna().sum().sum()),
        "n_duplicated_rows": int(df.duplicated().sum()),
        "target_positive": int(df[target].sum()),
        "target_prevalence": float(df[target].mean()),
        "flags_or_positive": int(flags_or.sum()),
        "flags_or_mismatch": int((flags_or != df[target]).sum()),
        "type_counts": {k: int(v) for k, v in df["Type"].value_counts().items()},
    }
    if expected:
        checks = {
            "n_rows": result["n_rows"] == expected["n_rows"],
            "n_cols": result["n_cols"] == expected["n_cols"],
            "n_positive": result["target_positive"] == expected["n_positive"],
            "flags_or_positive": result["flags_or_positive"] == expected["flags_or_positive"],
            "flags_or_mismatch": result["flags_or_mismatch"] == expected["flags_or_mismatch"],
            "n_missing_cells": result["n_missing_cells"] == expected["n_missing_cells"],
        }
        result["expected_checks"] = checks
        result["all_checks_passed"] = all(checks.values())
    return result


def add_engineered(df):
    """物理构特征：ΔT (K) 与 Power (W)。逐行确定性计算，不构成泄漏。"""
    out = df.copy()
    out["delta_t"] = out["Process temperature [K]"] - out["Air temperature [K]"]
    out["power"] = out["Torque [Nm]"] * out["Rotational speed [rpm]"] * 2 * np.pi / 60
    return out


def make_xy(df, cols_cfg, feature_set="raw"):
    """泄漏隔离后的特征矩阵与目标。禁列出现在的特征矩阵会直接断言失败。"""
    forbidden = set(cols_cfg["forbidden_columns"])
    numeric = list(cols_cfg["numeric_features"])
    if feature_set == "extended":
        numeric = numeric + list(cols_cfg["engineered_features"].keys())
    elif feature_set != "raw":
        raise ValueError(f"unknown feature_set: {feature_set}")
    feature_cols = numeric + list(cols_cfg["categorical_features"])
    assert forbidden.isdisjoint(feature_cols), f"泄漏列混入特征: {forbidden & set(feature_cols)}"
    X = df[feature_cols].copy()
    y = df[cols_cfg["target"]].astype(int).copy()
    assert set(X.columns).isdisjoint(forbidden)
    return X, y, numeric


# ---------------------------------------------------------------- 步骤 3：切分与折清单


def make_split(y, test_size, seed):
    sss = StratifiedShuffleSplit(n_splits=1, test_size=test_size, random_state=seed)
    train_idx, test_idx = next(sss.split(np.zeros(len(y)), y))
    return np.sort(train_idx), np.sort(test_idx)


def make_folds(y_train, seeds, n_splits):
    """每个种子一套分层折；返回 {seed: [(tr_idx, va_idx), ...]}（训练集内索引）。"""
    folds = {}
    for seed in seeds:
        skf = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=seed)
        folds[seed] = [(tr, va) for tr, va in skf.split(np.zeros(len(y_train)), y_train)]
    return folds


def fold_hash(folds_for_seed):
    """同种子下所有实验格共享同一套折；哈希用于一致性检查。"""
    parts = []
    for tr, va in folds_for_seed:
        parts.append(hashlib.sha256(np.sort(va).tobytes()).hexdigest())
    return sha256_obj(parts)


# ---------------------------------------------------------------- 步骤 5：预处理与模型


def build_pipeline(cols_cfg, model_name, feature_set, class_weight, seed, model_cfg):
    numeric = list(cols_cfg["numeric_features"])
    if feature_set == "extended":
        numeric = numeric + list(cols_cfg["engineered_features"].keys())
    categorical = list(cols_cfg["categorical_features"])

    num_steps = [("imputer", SimpleImputer(strategy="median"))]
    if model_name == "logistic_regression":
        num_steps.append(("scaler", StandardScaler()))
    num_pipe = Pipeline(num_steps)
    cat_pipe = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("onehot", OneHotEncoder(drop="first", handle_unknown="ignore")),
        ]
    )
    pre = ColumnTransformer(
        [("num", num_pipe, numeric), ("cat", cat_pipe, categorical)]
    )

    cw = "balanced" if class_weight == "balanced" else None
    if model_name == "logistic_regression":
        m = model_cfg["logistic_regression"]
        clf = LogisticRegression(
            C=m["C"], penalty=m["penalty"], solver=m["solver"],
            max_iter=m["max_iter"], class_weight=cw, random_state=seed,
        )
    elif model_name == "cart":
        m = model_cfg["cart"]
        clf = DecisionTreeClassifier(
            criterion=m["criterion"], max_depth=m["max_depth"],
            min_samples_leaf=m["min_samples_leaf"], class_weight=cw,
            random_state=seed,
        )
    elif model_name == "dummy":
        clf = DummyClassifier(strategy="prior")
    else:
        raise ValueError(f"unknown model: {model_name}")
    return Pipeline([("preprocess", pre), ("model", clf)])


# ---------------------------------------------------------------- 步骤 6-8：OOF、阈值、选模


def run_oof_cell(X_train, y_train, folds, cols_cfg, model_name, feature_set, class_weight, model_cfg):
    """跑一格：3 种子 × 5 折，返回每折 AP 与池化 OOF 预测。"""
    fold_scores = []
    oof_frames = []
    for seed, fold_list in folds.items():
        for fold_id, (tr, va) in enumerate(fold_list):
            pipe = build_pipeline(cols_cfg, model_name, feature_set, class_weight, seed, model_cfg)
            pipe.fit(X_train.iloc[tr], y_train.iloc[tr])
            p = pipe.predict_proba(X_train.iloc[va])[:, 1]
            fold_scores.append(
                {"seed": seed, "fold": fold_id, "ap": average_precision_score(y_train.iloc[va], p)}
            )
            oof_frames.append(
                pd.DataFrame({"row": X_train.index[va], "seed": seed, "y": y_train.iloc[va].to_numpy(), "p": p})
            )
    return fold_scores, pd.concat(oof_frames, ignore_index=True)


def f1_max_threshold(y, p):
    thresholds = np.unique(p)
    best_t, best_f1 = 0.5, -1.0
    for t in thresholds:
        f1 = f1_score(y, (p >= t).astype(int))
        if f1 > best_f1:
            best_f1, best_t = f1, float(t)
    return best_t, best_f1


def recall_floor_threshold(y, p, floor=0.8):
    """recall >= floor 的运行点中取 precision 最高者。"""
    prec, rec, thr = precision_recall_curve(y, p)
    # precision_recall_curve 的 thr 比 prec/rec 少一个元素，对齐后筛选
    ok = rec[:-1] >= floor
    if not ok.any():
        return None, None, None
    idx = np.argmax(prec[:-1][ok])
    return float(thr[ok][idx]), float(prec[:-1][ok][idx]), float(rec[:-1][ok][idx])


def select_cell(cell_stats, near_tie_sd_factor=1.0):
    """计划 §4.2：均值最高优先；近似持平时按简单度（原始特征 > LR > 无权）。"""
    order = sorted(cell_stats, key=lambda c: -c["mean_ap"])
    best, second = order[0], order[1]
    diff = best["mean_ap"] - second["mean_ap"]
    paired_sd = float(np.std(np.array(best["aps"]) - np.array(second["aps"]), ddof=1))
    if diff < near_tie_sd_factor * paired_sd:
        def simplicity(c):
            return (
                0 if c["feature_set"] == "raw" else 1,
                0 if c["model"] == "logistic_regression" else 1,
                0 if c["class_weight"] == "none" else 1,
            )
        tied = [c for c in (best, second)]
        chosen = sorted(tied, key=simplicity)[0]
        reason = f"near-tie (diff={diff:.4f} < sd={paired_sd:.4f})，按简单度选 {chosen['cell']}"
    else:
        chosen = best
        reason = f"mean AP 最高（{best['mean_ap']:.4f}，领先 {diff:.4f} >= sd {paired_sd:.4f}）"
    return chosen, reason


def bootstrap_ap_ci(y, p, n_resamples, seed):
    """分层 bootstrap：正负类分别有放回重抽样，AP 的 95% 百分位 CI。"""
    rng = np.random.default_rng(seed)
    y = np.asarray(y)
    p = np.asarray(p)
    pos_idx, neg_idx = np.where(y == 1)[0], np.where(y == 0)[0]
    aps = []
    for _ in range(n_resamples):
        idx = np.concatenate([rng.choice(pos_idx, len(pos_idx), replace=True),
                              rng.choice(neg_idx, len(neg_idx), replace=True)])
        aps.append(average_precision_score(y[idx], p[idx]))
    return float(np.percentile(aps, 2.5)), float(np.percentile(aps, 97.5))
