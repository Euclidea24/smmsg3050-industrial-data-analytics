# 11 · 展示内容基线（10 页 / 3 人 / 11 分钟）

**Status:** content baseline — 先定内容；PPT 与演讲稿随后按这份文件生成，在内容确认前不改 PPT。  
**Based on:** PR #11 head `7974eb4`（2026-12-01）；`reports/tables/rf_test_metrics.json`、`ai4i_test_metrics.json`、`ap97_*` 产物。  
**Audience:** SMMG3050 课程展示；3 人 11 分钟 + 4 分钟 Q&A。

## 1. 结论先行

- **主结果用 RF 0.9015**：输入是 5 个原始传感量 + Type + ΔT/Power，没有故障标志，也没有规则裕度。
- **RF-PHYS 0.9158 不能当主结果**：它的 6 个“物理特征”就是 HDF/PWF/OSF 的**标签生成阈值**，属于 rule-derived leakage；0.92 天花板也是用同一套规则区域推出来的，循环论证。
- **测试集已经评了 3 次**：CART 0.6634 → RF 0.9015 → RF-PHYS 0.9158；同一批 3,000 行、seed 42；`test_evaluation_number=3`。0.9015 是第二次 test，不是干净 holdout；0.9158 是第三次，更不是。
- **不再做第四次 test**；后续比较只在 OOF/训练集内做。
- 评分表的 **Accuracy 20% 是报告描述准确**，不是模型 accuracy；模型 accuracy 是 99.17%，主指标是 AP 0.9015。

## 2. 必须统一的数字

| 模型 | 特征 | OOF AP（同折） | 测试 AP [95% CI] | 阈值 | TP/FP/FN/TN | precision / recall | 评估次序 |
|---|---|---:|---|---:|---|---|---|
| CART C7 | 原始 + ΔT/Power | 0.5817（矩阵口径 0.5811） | 0.6634 [0.5795, 0.7407] | 0.8276 | 59/0/43/2898 | 1.000 / 0.578 | #1 |
| RF | 原始 + ΔT/Power | 0.8706 ± 0.038 | 0.9015 [0.8481, 0.9466] | 0.3789 | 86/9/16/2889 | 0.9053 / 0.8431 | #2 |
| RF-PHYS | 原始 + 规则裕度 | 0.8971 ± 0.034 | 0.9158 [0.8625, 0.9575] | 0.6767 | 81/2/21/2896 | 0.976 / 0.794 | #3（rule-derived） |
| HistGB | 原始 + ΔT/Power | 0.8504 ± 0.049 | — | — | — | — | OOF 对照 |

补充数字：

- 数据：10,000 × 14；339 正例（3.39%）；五标志 OR=348；27 行不一致 = 18 RNF-only + 9 no-mode；0 缺失、0 重复。
- 切分：70/30，seed 42；训练 7,000 / 237 正例；测试 3,000 / 102 正例。
- RF recall≥0.80 备选点：阈值 0.2778，TP88/FP15/FN14/TN2883，precision 0.8544，recall 0.8627。
- RF-PHYS 的 0.9158 **不计入公平模型比较**；只在第 10 页作为泄漏案例。

## 3. 10 页内容大纲

| 页 | 标题 | 讲者 | 时间 | 这一页必须说清的一句话 |
|---:|---|---|---|---|
| 1 | Failure Detection | Euclidea24 | 1–3 共 3:35 | 这是合成快照上的二分类，不是 RUL/时间序列；漏报和误报都有代价 |
| 2 | Data Audit | Euclidea24 | 同上 | 10,000×14、339 故障、五种模式；五旗 OR=348 与 339 有 27 行不符 |
| 3 | Leakage Controls | Euclidea24 | 同上 | 删两个 ID 和五个标志；70/30 封卷；ΔT/Power 逐行算；预处理只在训练折 fit；断言强制 |
| 4 | Eight-Cell Matrix | Lzh328-SMMG | 4–6 共 3:45 | LR/CART × 原始/扩展 × 无权/平衡；同折 5×3；每格 15 个 OOF AP；C7 胜出 |
| 5 | OOF Screening | Lzh328-SMMG | 同上 | RF 0.8706 > HistGB 0.8504 > C7 0.5817；RF 仅凭 OOF 晋级；RF vs HistGB 不宣称显著 |
| 6 | Frozen Thresholds | Lzh328-SMMG | 同上 | 阈值 0.3789 来自池化 OOF 的 F1 最大点；测试前冻结；全训练集重拟合 |
| 7 | Test Reuse: Three Evaluations | HapLotes405-1000 | 7–9 共 3:40 | 同一 3,000 行评了三次：CART/RF/RF-PHYS；`test_evaluation_number=3`；importance 也用 test；到此为止 |
| 8 | Alarm Trade-offs | HapLotes405-1000 | 同上 | RF 9 误报 / 16 漏报；C7 0 误报 / 43 漏报；0.2778 点换成 15 误报 / 14 漏报；按成本选点 |
| 9 | Interpretation, Limits & Conclusion | HapLotes405-1000 | 同上 | RF 在看转速/ΔT/磨损/功率；16 个漏报是磨损型；0.9015 是主结果，0.9158 是规则泄漏 |
| 10 | Q&A Evidence | 三人按题回答 | Q&A 4:00 | `run_ap97.py` 的六项阈值构造、三份测试 JSON、评估次序、相关热图 |

### 逐页要点

**第 1 页 · Failure Detection（Euclidea24）**

- 工业问题：非计划停机；事后维修、定期维护、预测性维护三种策略。
- 任务：输入 5 路传感器 + Type；输出故障概率；用于报警阈值决策。
- 关键限定：AI4I 是合成数据；一行是一个快照；不是 RUL，不是时间序列。
- 数字：3.39% 故障率（339/10,000）。

**第 2 页 · Data Audit（Euclidea24）**

- 10,000×14；0 缺失、0 重复。
- 五种故障模式：TWF 46、HDF 115、PWF 95、OSF 98、RNF 19。
- 五旗 OR=348 vs 标签 339；27 行不一致：18 行 RNF-only、9 行 no-mode。
- 机型 L 6,000 / M 2,997 / H 1,003；故障率 L 3.92% / M 2.77% / H 2.09%。
- 结论：五旗是事后答案，全部禁止入模；`Machine failure` 是唯一真值。

**第 3 页 · Leakage Controls（Euclidea24）**

- 删除 `UDI`、`Product ID`、`TWF/HDF/PWF/OSF/RNF`；保留 5 传感量 + Type。
- 70/30 分层切分（seed 42）；3,000 行 test 立即封存。
- ΔT 和 Power 是逐行确定性计算，不依赖标签。
- 预处理只在训练折 fit；测试折不参与 scaler/编码。
- 自动断言：禁列为零、训练/测试互斥、折哈希一致、scaler 均值等于训练折。

**第 4 页 · Eight-Cell Matrix（Lzh328-SMMG）**

- C1–C8 = 2 模型（LR / 浅 CART）× 2 特征集（原始 / +ΔT+Power）× 2 权重（无 / balanced）。
- 5 折 × 3 种子（42/2026/3050），每格 15 个 OOF AP。
- C7 按“均值差 < 配对 SD 就取更简单”的预注册规则胜出；C8 均值最高但差距 0.0090 < SD 0.0980。

**第 5 页 · OOF Screening（Lzh328-SMMG）**

- 同折 OOF：RF 0.8706 ± 0.038、HistGB 0.8504 ± 0.049、C7 0.5817。
- RF 与 HistGB 均值差 0.0202，小于折间 SD；**只报均值排序，不说显著**。
- RF-PHYS 的 OOF 0.8971 也来自规则裕度特征，放到第 10 页说明；不在这里当公平提升。

**第 6 页 · Frozen Thresholds（Lzh328-SMMG）**

- 阈值 = 池化 OOF 上最大化 F1：RF 0.3789。
- 备选 recall≥0.80 点：0.2778（TP88/FP15/FN14/TN2883）。
- 阈值在测试前冻结；最终 RF 在全部 7,000 行训练集上重拟合。
- 不把 0.5 当默认阈值；类权重会抬高概率。

**第 7 页 · Test Reuse: Three Evaluations（HapLotes405-1000）**

- 同一批 3,000 行、seed 42，依次评估：
  - #1 CART C7：AP 0.6634；
  - #2 RF：AP 0.9015；
  - #3 RF-PHYS：AP 0.9158。
- `rf_test_metrics.json` / `ap97_test_metrics.json` 记录 `test_evaluation_number=3`。
- RF 的 permutation importance 也用了 test 标签。
- 明确说：0.9015 是第二次、0.9158 是第三次，**都不是干净 holdout**；偏离原定“test 只评一次”协议；不再做第四次。

**第 8 页 · Alarm Trade-offs（HapLotes405-1000）**

- RF @0.3789：TP86/FP9/FN16/TN2889；precision 0.9053、recall 0.8431。
- C7 @0.8276：TP59/FP0/FN43/TN2898；precision 1.0、recall 0.5784。
- RF @0.2778：TP88/FP15/FN14/TN2883；precision 0.8544、recall 0.8627。
- 结论：零误报不是免费；按工厂成本矩阵选工作点。

**第 9 页 · Interpretation, Limits & Conclusion（HapLotes405-1000）**

- RF 置换重要性：转速 0.374、ΔT 0.314、磨损 0.237、功率 0.209、扭矩 0.061；两个温度 ≈ 0。
- 16 个漏报：磨损中位约 213 min，扭矩/功率接近正常——磨损型、单传感器不显眼。
- 局限：合成数据；RNF 随机；测试只有 102 正例，CI 宽；快照忽略时间；阈值要按成本重设。
- **RF-PHYS 的物理裕度特征 = 标签生成阈值**（HDF 1380/8.6、PWF 3500/9000、OSF wear×torque/11000-13000），属于 rule-derived leakage；0.92 天花板用同一规则区域推导，循环论证；0.9158 不算公平提升。
- 结论：**RF 0.9015 是主结果**；0.9158 只作泄漏案例；不再做第四次 test。

**第 10 页 · Q&A Evidence（三人）**

- `run_ap97.py` 第 38 行起的六项特征构造；标出 HDF/PWF/OSF 阈值。
- 三份测试 JSON：CART 0.6634、RF 0.9015、RF-PHYS 0.9158；评估次序 #1/#2/#3。
- `run_ai4i_matrix.py`、`run_rf_final.py`、`run_ap97.py`、`run_ap97_round2.py`、`run_ap97_round3.py` 的复现命令。
- 相关热图：单特征 |ρ| ≤ 0.17，说明必须建模组合。

## 4. 三人分工

| 讲者 | 页 | 时间 | 核心问题 | 关键点 |
|---|---|---:|---|---|
| **Euclidea24** | 1–3 | **3:35** | 什么输入可信？ | 任务定义、数据审计、27 行不一致、泄漏控制与断言 |
| **Lzh328-SMMG** | 4–6 | **3:45** | 怎么选模、怎么定报警点？ | 8 格矩阵、同折 OOF、RF/HistGB、阈值 0.3789、备选 0.2778 |
| **HapLotes405-1000** | 7–9 | **3:40** | 结果能支持什么？ | 三次 test、误报/漏报、RF 重要性、RF-PHYS 泄漏、结论 |
| 三人 | 10 | Q&A 4:00 | 证据在哪？ | 三份 JSON、特征构造、复现命令 |

总时长：3:35 + 3:45 + 3:40 = **11:00**；Q&A 4:00。

## 5. 必须改掉的旧说法

| 旧说法 | 改成 |
|---|---|
| “test set used exactly twice” | **三次**：CART、RF、RF-PHYS；`test_evaluation_number=3` |
| “second test evaluation”（指 RF） | RF 是 #2；RF-PHYS 是 #3；0.9015/0.9158 都不是干净 holdout |
| “~20 paired SDs” | 删；改报同折 OOF 0.8706 / 0.8504 / 0.5817；RF vs HistGB 不宣称显著 |
| “one command to reproduce” | 主 pipeline + RF + RF-PHYS 分开：`run_ai4i_matrix.py`、`run_rf_final.py`、`run_ap97.py`（+ round2/round3） |
| “RF-PHYS 0.9158 is our best model” | 它是 rule-derived leakage；只放第 10 页备答，不当主结果 |
| “0.92 ceiling proves no leakage” | 天花板用同一套规则区域推导，循环论证 |

## 6. RF-PHYS 为什么是规则衍生泄漏

`scripts/run_ap97.py` 第 38–49 行：

- `hdf_speed_margin = 1380 - speed`
- `hdf_dt_margin = 8.6 - delta_t`
- `pwf_low_margin = 3500 - power`
- `pwf_high_margin = power - 9000`
- `osf_wear_torque = wear * torque`
- `osf_ratio = wear * torque / (11000 / 12000 / 13000 by Type)`

这些不是普通的物理变换，而是 HDF/PWF/OSF 三个故障模式的**精确触发阈值**。把裕度当特征，等于把“标签是怎么生成的”直接告诉模型；虽然没有用五个 flag 列，但功能上等价于规则泄漏。

`run_ap97_round3.py` 的 0.92 天花板是在同一套 HDF/PWF/OSF 区域内算“区内 100% 故障”，再用它推 AP 上限；这是循环论证，不能证明“没有泄漏”。

报告/答辩口径：**RF 0.9015 是主结果；RF-PHYS 0.9158 是规则衍生泄漏案例，不作为公平模型提升。**

## 7. Q&A 预案

1. **为什么 test 评了三次？**
   - 同一 3,000 行、seed 42；第一次 CART、第二次 RF、第三次 RF-PHYS；都披露；0.9015/0.9158 都不是独立最终成绩；不再做第四次。
2. **RF-PHYS 0.9158 不是更高吗？**
   - 它的特征直接编码 HDF/PWF/OSF 的标签阈值；属于 rule-derived leakage；0.92 天花板也是同一套规则推的；不把它当公平提升。
3. **为什么用 RF，不用深度学习？**
   - 表格快照、10,000 行、5 个传感器；RF 在 OOF 上已 0.8706；深度模型没有证据更好，且可解释性更差。
4. **“20 paired SDs”怎么算？**
   - 已删；按折级 SD 复算 RF−C7 约 7.6×、HistGB−C7 约 5.5×；若按均值标准误约 18×；口径未统一，不引用 20×。
5. **一条命令能复现吗？**
   - 不能；主 pipeline、RF、RF-PHYS 是不同脚本；第 10 页列全。
6. **accuracy 99.17% 很高，为什么还看 AP？**
   - 96.6% 是正常样本；全判正常也有 96.6% accuracy；AP 才反映故障排序。
7. **为什么不用 SECOM/SpaDC？**
   - 本期主线是 AI4I；SECOM/SpaDC 是备选/后续，不在本次结果里。

## 8. 待队友确认

1. **Headline 是否用 RF 0.9015、RF-PHYS 只放第 10 页备答**（建议：是）。
2. **三次 test 的披露口径**：是否接受“同一 3,000 行、#1/#2/#3、不再第四次”的写法。
3. **删除“20 paired SDs”和“one command”**，改成同折 OOF 与分脚本复现。
4. **第 9 页是否兼作 Conclusion**（建议标题改为 “Interpretation, Limits & Conclusion”）。
5. **Q&A 归属**：RF-PHYS 泄漏由 C（HapLotes405-1000）主答；test reuse 由 C/B 补答。
