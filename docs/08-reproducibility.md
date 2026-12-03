# 08 · Reproducibility

**Rubric:** Accuracy (20 points) · Evaluation (6 points)  
**Owner:** TBD  
**Status:** 主 pipeline 首跑完成（2026-11-30）；随机森林正式重评完成（2026-12-01，AP 0.9015，第 2 次、已披露的测试集评估）；AP 冲关三轮完成（2026-12-01，RF-PHYS AP 0.9158，第 3 次、已披露的测试集评估；无泄漏天花板约 0.92 已达）

## Environment

| Item | Value |
|---|---|
| OS | Windows 11 (10.0.26200) |
| Python | 3.12.16 |
| Key packages | pandas 3.0.2, numpy 2.4.4, scikit-learn 1.9.0, matplotlib 3.10.9, PyYAML 6.0.3, scipy 1.18.1（见 `requirements.txt`） |
| Hardware | Intel64 Family 6 Model 170（x86-64），首跑约 27 秒 |
| Random seed | 切分 42；CV 种子 42 / 2026 / 3050；bootstrap 种子 42 |

## Data acquisition

1. Download: UCI 601 页面或 `curl -L -o ai4i.zip "https://archive.ics.uci.edu/static/public/601/ai4i+2020+predictive+maintenance+dataset.zip"`，解压到 `data/raw/601-ai4i+2020+predictive+maintenance+dataset/extracted/`
2. Expected files and checksums: `ai4i2020.csv` SHA-256 `dc6630cd9b1f0f853922fad78a1b6436570d3f1ec863f1dd5c4340ac56bc8a8e`（首跑时实测并记录于 `data/interim/ai4i_audit.json`；main 的 `docs/data-sources.md` §3 尚未收录此文件，本文首次登记）
3. Placement: `data/raw/`（zip 已入库；extracted/ 为本地工作副本，不入库）

## Reproduction commands

| Output | Command | Runtime |
|---|---|---|
| 全流程（步骤 1-10） | `python scripts/run_ai4i_matrix.py --config configs/ai4i_matrix.yaml` | 约 27 秒 |
| 泄漏/审计/评估检查 | `python tests/test_ai4i_audit.py && python tests/test_ai4i_leakage.py && python tests/test_ai4i_eval.py`（亦兼容 pytest） | 约 8 秒 |
| 强模型筛选（OOF，不触测试集） | `python scripts/stronger_models_check.py` | 约 17 秒 |
| 随机森林正式重评（第 2 次测试评估） | `python scripts/run_rf_final.py` | 约 19 秒 |
| AP 冲关第 1 轮：物理特征+7 候选 OOF 筛选（第 3 次测试评估） | `python scripts/run_ap97.py`（需 lightgbm） | 约 79 秒 |
| AP 冲关第 2 轮：失分诊断+集成尝试（纯 OOF） | `python scripts/run_ap97_round2.py`（需 lightgbm） | 约 121 秒 |
| AP 冲关第 3 轮：规则决定性审计+时序特征+stacking（纯训练集） | `python scripts/run_ap97_round3.py`（需 lightgbm） | 约 197 秒 |
| 特征提取消融：5 种派生列各自单独加入原始特征集（纯 OOF，不触测试集） | `python scripts/run_feature_ablation.py` | 约 6 分钟（13 配置 × 15 折）；产出 `reports/tables/ap100_extraction.csv` / `_dropone.csv` / `.json` |
| 测试集披露计数核对：3 次模型评估 + 1 次置换重要性（同属 #2 的脚本，不选任何东西） | `python scripts/run_rf_final.py`（同一次运行） | 见 `reports/tables/rf_test_metrics.json` |

## Clean-machine test

| Date | Machine | Result | Notes |
|---|---|---|---|
| | | | （待 12-02 复跑彩排时填写） |

Known nondeterminism: 无已知不确定性；同环境同配置复跑 AP 差异应小于 1e-6（计划 §3 步骤 10 判据）。

## Number index

| Report location | Value | Commit | Command | Config | Data checksum | Output key | Verified by |
|---|---|---|---|---|---|---|---|
| 报告 §5 表：测试集主指标 | AP = 0.6634 [95% CI 0.5795, 0.7407] | 0dbc98c | `python scripts/run_ai4i_matrix.py --config configs/ai4i_matrix.yaml` | configs/ai4i_matrix.yaml | dc6630cd…bc8a8e | reports/tables/ai4i_test_metrics.json → `ap`, `ap_ci95` | 待复核 |
| 报告 §5 表：测试集混淆矩阵（阈值 0.8276） | TP=59, FP=0, FN=43, TN=2898 | 0dbc98c | 同上 | 同上 | 同上 | ai4i_test_metrics.json → `confusion_at_f1_max` | 待复核 |
| 报告 §4 表：8 格 OOF AP | 见 ai4i_matrix_oof.csv（C1–C8，各 15 个折外分数） | 0dbc98c | 同上 | 同上 | 同上 | reports/tables/ai4i_matrix_oof.csv | 待复核 |
| 报告 §5：常数基线 | AP = 0.0340，accuracy = 0.9660 | 0dbc98c | 同上 | 同上 | 同上 | reports/tables/ai4i_baseline.csv | 待复核 |
| 报告 §6：置换重要性 | 见 ai4i_importance.csv（选中格 C7，15 折均值±SD） | 0dbc98c | 同上 | 同上 | 同上 | reports/tables/ai4i_importance.csv | 待复核 |
| 报告 §5 表：测试集主指标（随机森林，第 2 次评估） | AP = 0.9015 [95% CI 0.8481, 0.9466]，ROC-AUC = 0.9754 | 68db4ba | `python scripts/run_rf_final.py` | 脚本内参数（n=300，seed 42） | dc6630cd…bc8a8e | reports/tables/rf_test_metrics.json → `test_ap`, `test_ap_ci95`, `test_roc_auc` | 待复核 |
| 报告 §5 表：RF 混淆矩阵（阈值 0.3789） | TP=86, FP=9, FN=16, TN=2889（精确率 0.905，召回 0.843） | 68db4ba | 同上 | 同上 | 同上 | rf_test_metrics.json → `confusion_at_f1max` | 待复核 |
| 报告 §6：RF 置换重要性 | 转速 0.374 > ΔT 0.314 > 磨损 0.237 > 功率 0.209 > 扭矩 0.061 | 68db4ba | 同上 | 同上 | 同上 | reports/tables/rf_importance.csv | 待复核 |
| 报告 §5 表：测试集主指标（RF-PHYS，第 3 次评估） | AP = 0.9158 [95% CI 0.8625, 0.9575]，ROC-AUC = 0.9813 | b01b71f | `python scripts/run_ap97.py` | 脚本内参数（RF n=300，seed 42） | dc6630cd…bc8a8e | reports/tables/ap97_test_metrics.json → `test_ap`, `test_ap_ci95` | 待复核 |
| 报告 §5 表：RF-PHYS 混淆矩阵（阈值 0.6767） | TP=81, FP=2, FN=21, TN=2896（精确率 0.976，召回 0.794） | b01b71f | 同上 | 同上 | 同上 | ap97_test_metrics.json → `confusion_at_f1max` | 待复核 |
| 报告 §8：无泄漏 AP 天花板论证 | HDF/PWF/OSF 区域 100% 为故障（216/237 正例，决定论）；磨损≥200 窗口仅 15.5%（随机）→ 天花板约 0.92 | b01b71f | `python scripts/run_ap97_round3.py` | — | dc6630cd…bc8a8e | 控制台 Part A 输出 | 待复核 |
| 报告 §4 附表：AP 冲关 OOF 筛选 | 见 ap97_oof_screening.csv（7 候选）、ap97_round2_oof.csv（4 候选）、ap97_round3_oof.csv（6 候选） | b01b71f | `python scripts/run_ap97*.py` | — | 同上 | reports/tables/ap97_*_oof*.csv | 待复核 |

注：首跑在代码提交前执行，`reports/tables/ai4i_run_manifest.json` 中的 `commit` 字段记录的是基线提交 d4775ea；生成这些数字的代码即提交 0dbc98c，二者代码内容一致。
