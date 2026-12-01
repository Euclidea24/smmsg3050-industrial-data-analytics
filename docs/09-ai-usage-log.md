# 09 · AI Usage Log

**Course policy:** AI tools are permitted for the project only, not for homework or exams. Every member must be able to explain the submitted work.

| Date | Member | Tool / model | Purpose | Prompt summary | Output used in | Verified by |
|---|---|---|---|---|---|---|
| 2026-11-30 | Lzh328-SMMG | Kimi（Moonshot AI） | 按 docs/10 方法计划实现并运行 AI4I 主 pipeline（步骤 1-10）：审计、泄漏隔离、切分、EDA、8 格 OOF 矩阵、选模、阈值冻结、单次测试评估、解释表 | “我们最后选择的是 AI4I 2020，按照库里的 guideline 开始着手完成这个项目” | src/ai4i_pipeline.py、scripts/run_ai4i_matrix.py、configs/ai4i_*.yaml、tests/、reports/tables/、figures/、docs/08 | 9 项检查测试全部通过；数值为脚本实际输出，待 Lzh328-SMMG 复核 |
| 2026-12-01 | Lzh328-SMMG | Kimi（Moonshot AI） | 强模型 OOF 筛选（CART/LR/RF/HistGB，不触测试集）+ 随机森林正式重评：冻结阈值、第 2 次（已披露）测试集评估、置换重要性、漏报画像 | “这个八格矩阵的 AP 有点低了，什么原因？能不能再找个好一点的模型” | scripts/stronger_models_check.py、scripts/run_rf_final.py、reports/tables/rf_test_metrics.json、reports/tables/rf_importance.csv、figures/rf_pr_curve.png、figures/rf_confusion_matrix.png、docs/08 | 两脚本在仓库环境实跑复现，与首次运行结果完全一致（AP 0.9015）；两次测试集评估均已披露，待 Lzh328-SMMG 复核 |
| 2026-12-01 | Lzh328-SMMG | Kimi（Moonshot AI） | AP 冲关三轮：物理规则裕度特征工程、7+4+6 候选 OOF 筛选、失分诊断（按失效模式）、规则决定性审计（天花板论证）、时序特征与 stacking 尝试；第 3 次（已披露）测试集评估 AP 0.9158；第 4 次评估门槛未达到未执行 | “试试能不能达到 0.97，不限方法” / “再接着试试追 0.97” | scripts/run_ap97.py、scripts/run_ap97_round2.py、scripts/run_ap97_round3.py、reports/tables/ap97_*.csv、reports/tables/ap97_test_metrics.json、requirements.txt、docs/08 | 三脚本在仓库环境实跑复现，与首次运行结果完全一致（AP 0.9158、区域审计 100%/15.5%）；三次测试集评估均已披露，待 Lzh328-SMMG 复核 |
| | | | | | | |

## Rules

- Log the tool and model name, not just "AI".
- Record what the output was used for (code, text, figure, analysis).
- Verify generated code by running it and reading it; verify generated text against sources.
- Never submit fabricated citations, dataset statistics, or results.
- Do not paste confidential or licensed data into external services.
- Include an AI usage statement in the final report, as required by the course.
