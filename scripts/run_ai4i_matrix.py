#!/usr/bin/env python3
"""AI4I 2020 主实验入口：执行 docs/10-methods-plan.md §3 的步骤 1-10。

用法（仓库根目录）::

    python scripts/run_ai4i_matrix.py --config configs/ai4i_matrix.yaml

产物路径全部写在配置与 docs/10-methods-plan.md §3 的产物列；测试集只评估一次。
与计划的偏差：环境无 pyarrow，计划的 .parquet 产物以 .csv 落盘（data/interim 不入库，
仅为本地中间结果）。
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import dendrogram, linkage
from sklearn.inspection import permutation_importance
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    precision_recall_curve,
    roc_auc_score,
)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src import ai4i_pipeline as ap


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="configs/ai4i_matrix.yaml")
    args = parser.parse_args()
    cfg = ap.load_yaml(args.config)
    cols = ap.load_yaml(cfg["columns_config"])

    Path("reports/tables").mkdir(parents=True, exist_ok=True)
    Path("figures").mkdir(exist_ok=True)
    Path("data/interim").mkdir(parents=True, exist_ok=True)

    # ---------- 步骤 1：审计与快照 ----------
    raw = ap.load_raw(cols["source_csv"], cols["csv_encoding"])
    audit = ap.audit(raw, cols["source_csv"], cols["expected_audit"])
    Path("data/interim/ai4i_audit.json").write_text(
        json.dumps(audit, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    pd.DataFrame(
        [(k, v) for k, v in audit.items() if not isinstance(v, (dict, list))],
        columns=["item", "value"],
    ).to_csv("reports/tables/ai4i_audit.csv", index=False)
    assert audit["all_checks_passed"], f"审计未通过: {audit['expected_checks']}"
    print(f"[1] 审计通过: {audit['n_rows']}×{audit['n_cols']}, 正例 {audit['target_positive']}, "
          f"标志OR {audit['flags_or_positive']}, 不符 {audit['flags_or_mismatch']}")

    # ---------- 步骤 2：泄漏隔离 ----------
    df = ap.add_engineered(raw)  # ΔT 与 Power 逐行确定性计算，切分前计算合法（计划 §4.1）
    X, y, _ = ap.make_xy(df, cols, "extended")  # extended 是超集；各格再选子列
    df.iloc[X.index].assign(**{cols["target"]: y}).to_csv("data/interim/ai4i_clean.csv", index=False)
    print(f"[2] 泄漏隔离: 禁列 {len(cols['forbidden_columns'])} 个均未入模")

    # ---------- 步骤 3：切分与冻结 ----------
    train_idx, test_idx = ap.make_split(y, cfg["split"]["test_size"], cfg["split"]["seed"])
    folds = ap.make_folds(y.iloc[train_idx], cfg["cv"]["seeds"], cfg["cv"]["n_splits"])
    fold_hashes = {str(s): ap.fold_hash(f) for s, f in folds.items()}
    splits_manifest = {
        "seed": cfg["split"]["seed"], "test_size": cfg["split"]["test_size"],
        "n_train": int(len(train_idx)), "n_test": int(len(test_idx)),
        "train_positive": int(y.iloc[train_idx].sum()), "test_positive": int(y.iloc[test_idx].sum()),
        "disjoint": bool(set(train_idx).isdisjoint(test_idx)),
        "train_idx_sha256": ap.sha256_obj(train_idx.tolist()),
        "test_idx_sha256": ap.sha256_obj(test_idx.tolist()),
        "fold_hashes": fold_hashes,
    }
    Path("data/interim/splits_ai4i.json").write_text(json.dumps(splits_manifest, indent=2), encoding="utf-8")
    assert splits_manifest["disjoint"] and splits_manifest["n_train"] + splits_manifest["n_test"] == len(y)
    print(f"[3] 切分冻结: 训练 {splits_manifest['n_train']}（正例 {splits_manifest['train_positive']}）"
          f"/ 测试 {splits_manifest['n_test']}（正例 {splits_manifest['test_positive']}），互斥✓")

    X_train, y_train = X.iloc[train_idx], y.iloc[train_idx]
    X_test, y_test = X.iloc[test_idx], y.iloc[test_idx]

    # ---------- 步骤 4：EDA ----------
    num_cols = list(cols["numeric_features"])
    desc = raw.groupby("Machine failure")[num_cols].describe().T
    desc.to_csv("reports/tables/ai4i_describe.csv")

    plot_df = pd.concat(
        [raw[raw["Machine failure"] == 1], raw[raw["Machine failure"] == 0].sample(1500, random_state=42)]
    )
    colors = plot_df["Machine failure"].map({0: "#4878d0", 1: "#d65f5f"})
    pd.plotting.scatter_matrix(plot_df[num_cols], c=colors, alpha=0.35, figsize=(11, 11), diagonal="hist")
    plt.suptitle(f"AI4I sensor scatter matrix (n={len(plot_df)}: all 339 failures + 1500 sampled non-failures)")
    plt.savefig("figures/ai4i_scatter_matrix.png", dpi=140, bbox_inches="tight")
    plt.close("all")

    corr_cols = num_cols + ["delta_t", "power", "Machine failure"]
    spearman = df[corr_cols].corr(method="spearman")
    Z = linkage(1 - spearman.abs(), method="average")
    order = dendrogram(Z, no_plot=True)["leaves"]
    ordered = spearman.index[order]
    fig, ax = plt.subplots(figsize=(7.5, 6.5))
    im = ax.imshow(spearman.loc[ordered, ordered], cmap="RdBu_r", vmin=-1, vmax=1)
    ax.set_xticks(range(len(ordered)), ordered, rotation=45, ha="right")
    ax.set_yticks(range(len(ordered)), ordered)
    fig.colorbar(im, label="Spearman correlation")
    ax.set_title(f"Reordered Spearman heatmap (n={len(df)})")
    plt.savefig("figures/ai4i_corr_heatmap.png", dpi=140, bbox_inches="tight")
    plt.close("all")
    print("[4] EDA 完成: describe 表 + 散点矩阵 + Spearman 重排热图")

    # ---------- 步骤 6：常数基线 ----------
    from sklearn.dummy import DummyClassifier
    dummy = DummyClassifier(strategy="prior").fit(X_train, y_train)
    p_dummy = dummy.predict_proba(X_test)[:, 1]
    baseline = pd.DataFrame(
        [
            {"model": "constant_prior", "ap_test": average_precision_score(y_test, p_dummy),
             "accuracy_test": float(dummy.score(X_test, y_test)),
             "train_prevalence": float(y_train.mean()), "test_prevalence": float(y_test.mean())}
        ]
    )
    baseline.to_csv("reports/tables/ai4i_baseline.csv", index=False)
    print(f"[6] 常数基线: AP={baseline['ap_test'][0]:.4f}（≈测试集 prevalence），accuracy={baseline['accuracy_test'][0]:.4f}")

    # ---------- 步骤 7：8 格矩阵 ----------
    cells = [
        {"cell": f"C{i+1}", "model": m, "feature_set": fs, "class_weight": cw}
        for i, (m, fs, cw) in enumerate(
            (m, fs, cw)
            for m in ["logistic_regression", "cart"]
            for fs in ["raw", "extended"]
            for cw in ["none", "balanced"]
        )
    ]
    # 按计划的格子编号：C1-C4 = LR（原始/扩展 × 无权/有权），C5-C8 = CART
    matrix_rows, oof_all, cell_stats = [], [], []
    for cell in cells:
        scores, oof = ap.run_oof_cell(
            X_train, y_train, folds, cols,
            cell["model"], cell["feature_set"], cell["class_weight"], cfg["models"],
        )
        aps_ = [s["ap"] for s in scores]
        for s in scores:
            matrix_rows.append({**cell, **s})
        oof["cell"] = cell["cell"]
        oof_all.append(oof)
        cell_stats.append({**cell, "aps": aps_, "mean_ap": float(np.mean(aps_)), "sd_ap": float(np.std(aps_, ddof=1))})
        print(f"[7] {cell['cell']} {cell['model']}/{cell['feature_set']}/{cell['class_weight']}: "
              f"OOF AP = {np.mean(aps_):.4f} ± {np.std(aps_, ddof=1):.4f}")
    pd.DataFrame(matrix_rows).to_csv("reports/tables/ai4i_matrix_oof.csv", index=False)
    pd.concat(oof_all, ignore_index=True).to_csv("data/interim/ai4i_oof_predictions.csv", index=False)

    # ---------- 步骤 8：选模与阈值（测试前冻结） ----------
    chosen, reason = ap.select_cell(cell_stats, cfg["selection"]["near_tie_sd_factor"])
    oof_chosen = pd.concat(oof_all, ignore_index=True)
    oof_chosen = oof_chosen[oof_chosen["cell"] == chosen["cell"]]
    t_f1, f1_at_t = ap.f1_max_threshold(oof_chosen["y"], oof_chosen["p"])
    t_rec, prec_rec, rec_rec = ap.recall_floor_threshold(
        oof_chosen["y"], oof_chosen["p"], cfg["threshold"]["recall_floor"]
    )
    threshold_doc = {
        "cell": chosen["cell"], "method": cfg["threshold"]["method"],
        "threshold_f1_max": t_f1, "oof_f1_at_threshold": f1_at_t,
        "recall_floor": cfg["threshold"]["recall_floor"],
        "threshold_recall_floor": t_rec, "precision_at_recall_floor": prec_rec,
        "frozen_at": datetime.now(timezone.utc).isoformat(),
    }
    th_path = Path("data/interim/ai4i_threshold.json")
    th_path.write_text(json.dumps(threshold_doc, indent=2), encoding="utf-8")
    threshold_doc["file_sha256"] = ap.sha256_file(th_path)
    th_path.write_text(json.dumps(threshold_doc, indent=2), encoding="utf-8")

    selected = {
        "selected_cell": chosen["cell"], "model": chosen["model"],
        "feature_set": chosen["feature_set"], "class_weight": chosen["class_weight"],
        "selection_reason": reason,
        "oof_ap_mean": chosen["mean_ap"], "oof_ap_sd": chosen["sd_ap"],
        "threshold_f1_max": t_f1, "threshold_recall_floor": t_rec,
        "threshold_file_sha256": threshold_doc["file_sha256"],
    }
    Path("configs/ai4i_selected.yaml").write_text(
        "# 由 scripts/run_ai4i_matrix.py 生成；选模规则见 docs/10-methods-plan.md §4.2\n"
        + ap.yaml.safe_dump(selected, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    print(f"[8] 选模: {chosen['cell']}（{reason}）；阈值 F1-max={t_f1:.4f} 已冻结")

    # ---------- 步骤 9：锁定测试，只评一次 ----------
    final_pipe = ap.build_pipeline(
        cols, chosen["model"], chosen["feature_set"], chosen["class_weight"],
        cfg["split"]["seed"], cfg["models"],
    )
    final_pipe.fit(X_train, y_train)
    p_test = final_pipe.predict_proba(X_test)[:, 1]
    ap_test = average_precision_score(y_test, p_test)
    ci_lo, ci_hi = ap.bootstrap_ap_ci(
        y_test.to_numpy(), p_test, cfg["evaluation"]["bootstrap_resamples"], cfg["evaluation"]["bootstrap_seed"]
    )
    pred = (p_test >= t_f1).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_test, pred).ravel()
    test_metrics = {
        "selected_cell": chosen["cell"], "n_test": int(len(y_test)),
        "test_positive": int(y_test.sum()), "test_prevalence": float(y_test.mean()),
        "ap": ap_test, "ap_ci95": [ci_lo, ci_hi],
        "roc_auc": float(roc_auc_score(y_test, p_test)),
        "threshold_f1_max": t_f1,
        "confusion_at_f1_max": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp),
                                "precision": float(tp / (tp + fp)), "recall": float(tp / (tp + fn))},
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "threshold_file_sha256": threshold_doc["file_sha256"],
    }
    assert tn + fp + fn + tp == len(y_test)
    Path("reports/tables/ai4i_test_metrics.json").write_text(
        json.dumps(test_metrics, indent=2), encoding="utf-8"
    )
    print(f"[9] 测试集（仅评一次）: AP={ap_test:.4f} [95% CI {ci_lo:.4f}, {ci_hi:.4f}], "
          f"ROC-AUC={test_metrics['roc_auc']:.4f}, TP={tp} FP={fp} FN={fn} TN={tn}")

    # ---------- 主图 1：PR 曲线 ----------
    fig, ax = plt.subplots(figsize=(7, 5.5))
    oof_df = pd.concat(oof_all, ignore_index=True)
    best_lr = max((c for c in cell_stats if c["model"] == "logistic_regression"), key=lambda c: c["mean_ap"])
    best_cart = max((c for c in cell_stats if c["model"] == "cart"), key=lambda c: c["mean_ap"])
    for c, color in [(best_lr, "#4878d0"), (best_cart, "#d65f5f")]:
        o = oof_df[oof_df["cell"] == c["cell"]]
        prec, rec, _ = precision_recall_curve(o["y"], o["p"])
        ax.plot(rec, prec, color=color, lw=1.8,
                label=f"{c['cell']} OOF (AP={c['mean_ap']:.3f}±{c['sd_ap']:.3f})")
    ax.axhline(y_test.mean(), ls="--", c="gray", label=f"prevalence={y_test.mean():.4f}")
    ax.scatter([test_metrics["confusion_at_f1_max"]["recall"]],
               [test_metrics["confusion_at_f1_max"]["precision"]],
               c="black", zorder=5, s=60,
               label=f"test point {chosen['cell']} (n={len(y_test)}, t={t_f1:.3f})")
    ax.set_xlabel("Recall"); ax.set_ylabel("Precision")
    ax.set_title("PR curve (OOF) with frozen test point")
    ax.legend(fontsize=8)
    plt.savefig("figures/ai4i_pr_curve.png", dpi=140, bbox_inches="tight")
    plt.close("all")

    # ---------- 主图 2：混淆矩阵 ----------
    cm = np.array([[tn, fp], [fn, tp]])
    cm_pct = cm / cm.sum(axis=1, keepdims=True)
    fig, ax = plt.subplots(figsize=(5, 4.5))
    im = ax.imshow(cm, cmap="Blues")
    labels = ["TN", "FP", "FN", "TP"]
    for i in range(2):
        for j in range(2):
            ax.text(j, i, f"{labels[i*2+j]}={cm[i,j]}\n({cm_pct[i,j]:.1%})",
                    ha="center", va="center",
                    color="white" if cm[i, j] > cm.max() / 2 else "black")
    ax.set_xticks([0, 1], ["pred: no failure", "pred: failure"])
    ax.set_yticks([0, 1], ["actual: no failure", "actual: failure"])
    ax.set_title(f"Confusion matrix, {chosen['cell']}, n={len(y_test)}, threshold={t_f1:.3f}")
    plt.savefig("figures/ai4i_confusion_matrix.png", dpi=140, bbox_inches="tight")
    plt.close("all")
    print("[9] 两张主图已生成")

    # ---------- 步骤 10：解释与运行清单 ----------
    feat_names = list(final_pipe.named_steps["preprocess"].get_feature_names_out())
    imp_rows = []
    for seed, fold_list in folds.items():
        for fold_id, (tr, va) in enumerate(fold_list):
            pipe = ap.build_pipeline(cols, chosen["model"], chosen["feature_set"],
                                     chosen["class_weight"], seed, cfg["models"])
            pipe.fit(X_train.iloc[tr], y_train.iloc[tr])
            r = permutation_importance(
                pipe, X_train.iloc[va], y_train.iloc[va],
                scoring="average_precision",
                n_repeats=cfg["evaluation"]["permutation_repeats"], random_state=seed,
            )
            for name, m_, s_ in zip(X_train.columns, r.importances_mean, r.importances_std):
                imp_rows.append({"feature": name, "seed": seed, "fold": fold_id,
                                 "ap_drop_mean": m_, "ap_drop_sd": s_})
    imp = (pd.DataFrame(imp_rows).groupby("feature")["ap_drop_mean"].agg(["mean", "std"])
           .sort_values("mean", ascending=False).reset_index())
    imp.to_csv("reports/tables/ai4i_importance.csv", index=False)

    err = X_test.copy()
    err["y_true"] = y_test.to_numpy()
    err["p"] = p_test
    fps = err[(err.y_true == 0) & (err.p >= t_f1)].nlargest(5, "p").assign(error="FP")
    fns = err[(err.y_true == 1) & (err.p < t_f1)].nsmallest(10, "p").assign(error="FN")
    pd.concat([fps, fns]).to_csv("reports/tables/ai4i_error_cases.csv")

    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    except Exception:
        commit = "unknown"
    manifest = {
        "experiment": cfg["experiment"], "commit": commit,
        "python": sys.version.split()[0],
        "packages": {p: __import__(p).__version__ for p in ["pandas", "numpy", "sklearn", "matplotlib", "yaml", "scipy"]},
        "config_sha256": ap.sha256_file(args.config),
        "data_sha256": audit["file_sha256"],
        "finished_at": datetime.now(timezone.utc).isoformat(),
    }
    Path("reports/tables/ai4i_run_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"[10] 解释与清单完成；运行提交 {commit[:8]}")


if __name__ == "__main__":
    main()
