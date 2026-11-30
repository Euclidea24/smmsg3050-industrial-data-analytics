"""泄漏与切分检查（docs/10-methods-plan.md §9.2）。

可用 pytest 运行，也可直接 `python tests/test_ai4i_leakage.py`。
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src import ai4i_pipeline as ap

COLS = ap.load_yaml("configs/ai4i_columns.yaml")


def test_forbidden_columns():
    df = ap.add_engineered(ap.load_raw(COLS["source_csv"], COLS["csv_encoding"]))
    X, y, _ = ap.make_xy(df, COLS, "extended")
    assert set(COLS["forbidden_columns"]).isdisjoint(X.columns)
    assert int(y.sum()) == COLS["expected_audit"]["n_positive"]


def test_split_disjoint():
    manifest = json.loads(Path("data/interim/splits_ai4i.json").read_text())
    assert manifest["disjoint"] is True
    assert manifest["n_train"] + manifest["n_test"] == 10000
    assert manifest["n_test"] == 3000


def test_fold_hash_stable():
    """同种子下各实验格共享同一套折：重建折清单，哈希应与冻结清单一致。"""
    df = ap.add_engineered(ap.load_raw(COLS["source_csv"], COLS["csv_encoding"]))
    _, y, _ = ap.make_xy(df, COLS, "extended")
    train_idx, _ = ap.make_split(y, 0.3, 42)
    folds = ap.make_folds(y.iloc[train_idx], [42, 2026, 3050], 5)
    manifest = json.loads(Path("data/interim/splits_ai4i.json").read_text())
    for seed, fold_list in folds.items():
        assert ap.fold_hash(fold_list) == manifest["fold_hashes"][str(seed)]


def test_scaler_fit_on_train_only():
    """预处理只在训练折 fit：scaler 均值必须等于训练折均值，而非全体数据。"""
    df = ap.add_engineered(ap.load_raw(COLS["source_csv"], COLS["csv_encoding"]))
    X, y, _ = ap.make_xy(df, COLS, "extended")
    train_idx, _ = ap.make_split(y, 0.3, 42)
    folds = ap.make_folds(y.iloc[train_idx], [42], 5)
    tr, _ = folds[42][0]
    cfg = ap.load_yaml("configs/ai4i_matrix.yaml")
    pipe = ap.build_pipeline(COLS, "logistic_regression", "extended", "none", 42, cfg["models"])
    pipe.fit(X.iloc[train_idx].iloc[tr], y.iloc[train_idx].iloc[tr])
    scaler = pipe.named_steps["preprocess"].named_transformers_["num"].named_steps["scaler"]
    expected = X.iloc[train_idx].iloc[tr][COLS["numeric_features"] + ["delta_t", "power"]].mean().to_numpy()
    assert np.max(np.abs(scaler.mean_ - expected)) < 1e-9


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"PASS {name}")
