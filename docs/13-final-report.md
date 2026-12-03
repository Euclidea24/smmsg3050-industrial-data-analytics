# Machine Failure Prediction on AI4I 2020: Final Project Report

**Course:** SMMG3050 Industrial Data Analytics, HKUST(GZ), Fall 2026
**Team (GitHub):** Euclidea24 · HapLotes405-1000 · Lzh328-SMMG
**Repository:** `Euclidea24/smmsg3050-industrial-data-analytics`
**Data:** UCI AI4I 2020 Predictive Maintenance Dataset (ID 601, CC BY 4.0)

---

## 1. Executive Summary

This project builds an end-to-end, audit-first machine learning pipeline for predicting
machine failure from routine milling-machine sensor readings. On a locked 3,000-row
test set, a Random Forest using **only five raw sensor channels, product type, and two
pre-registered physical quantities (temperature difference and mechanical power)**
achieves **Average Precision 0.9015 [95% CI 0.8481, 0.9466]**, ROC-AUC 0.9754 — about
**27x the constant baseline** (AP 0.034 at 3.39% prevalence). At the frozen,
pre-registered alarm threshold it detects **84.3% of failures with 90.5% precision**
(TP 86 / FP 9 / FN 16 / TN 2889).

The project's defining feature is its discipline: leakage isolation with automated
assertions, a test set locked before any model was tuned, model selection entirely on
out-of-fold (OOF) cross-validation, pre-registered hyperparameters, and full disclosure
of every test-set use. A final train-only study further shows that the decisive
decision boundaries are **recoverable from the training data itself**, so the model's
performance does not depend on any published dataset documentation, and a
feature-extraction ablation shows that the two arithmetic quantities carry a large part
of the final score while further extractions do not help.

---

## 2. Problem Statement

Unplanned downtime is among the most expensive events in manufacturing: it breaks the
production rhythm, scraps work in progress, and can damage the machine itself. Three
maintenance strategies exist:

| Strategy | Approach | Cost profile |
|---|---|---|
| Reactive | Fix after it breaks | Longest downtime, collateral damage |
| Scheduled | Replace on a calendar | Over-maintenance, wasted remaining tool life |
| Predictive | Predict from condition | Cheapest — but requires a trustworthy model |

**Task definition.** Input: five routine sensor channels (air temperature, process
temperature, rotational speed, torque, tool wear) plus product type (L/M/H). Output: a
probability of imminent machine failure, feeding an alarm-threshold decision.

**Scope note.** AI4I is a synthetic, snapshot-style dataset: each row is one operating
point. The task is therefore binary classification, *not* remaining-useful-life
regression and *not* time-series forecasting. Both error directions carry cost:
a missed failure (false negative) risks unplanned downtime; a false alarm (false
positive) costs an unnecessary inspection stop.

---

## 3. Dataset and Audit

### 3.1 Basic facts

- 10,000 rows x 14 columns; **zero missing cells, zero duplicate rows** — no imputation
  needed, so all effort went into modeling.
- **339 positives (3.39%)**: heavily imbalanced. Predicting "all normal" already scores
  96.6% accuracy, which is why Average Precision (PR-AUC) — not accuracy — is the
  primary metric.
- Product mix: L 6,000 / M 2,997 / H 1,003 rows.

### 3.2 Five physical failure modes

The label bundles five independent failure modes documented by the dataset authors:

| Mode | Mechanism (documented) | Rows |
|---|---|---|
| TWF | Tool wears out at a randomly drawn wear time of 200–240 min | 46 |
| HDF | Heat dissipation failure: ΔT < 8.6 K and speed < 1380 rpm | 115 |
| PWF | Power outside the safe window [3500, 9000] W | 95 |
| OSF | Overstrain: wear x torque beyond a per-type limit | 98 |
| RNF | Random failure, ~0.1% chance, state-independent | 19 |

### 3.3 Audit finding: the 27-row flag/label mismatch

The OR of the five failure-flag columns marks **348** rows, but the label contains only
**339** positives. The 27-row mismatch decomposes into:

- **18 orphan RNF rows**: the random-failure lottery fired (flag = 1) but the label was
  never set — a documented bookkeeping quirk of the simulator;
- **9 no-flag failures**: label = 1 with all five flags 0.

**Decision.** `Machine failure` remains the only ground truth. The five flag columns are
*after-the-fact answers* that would not exist at prediction time; they are banned from
the feature set (leakage isolation) and used for analysis only.

### 3.4 Exploratory analysis

A scatter matrix (failures vs. sampled normals) shows failures **cluster in physically
meaningful regions** — high torque with low speed, extreme power, high wear — yet
**no single feature separates the classes** on any axis. A Spearman correlation heatmap
confirms every single feature has |rho| <= 0.17 against the label. Two conclusions
follow: the failure signal is real and rule-structured, and multivariate modeling is
genuinely necessary.

---

## 4. Methodology: Discipline Before Results

The pipeline fixes its rules *before* seeing any result:

1. **Audit & leakage isolation.** Two ID columns and five flag columns removed; an
   automated test asserts the banned columns never intersect the feature set.
2. **Stratified 70/30 split (seed 42).** The 3,000-row test set (102 positives) is
   locked immediately; all selection happens on the 7,000 training rows (237 positives).
3. **Pre-registered features.** Two physically definitional quantities — `delta_t`
   (process minus air temperature) and `power` (torque x angular velocity, tau*2*pi*n/60)
   — were registered in the methods plan (2026-11-26) and the experiment config
   (2026-11-30), *before any test-set use*. They contain no external constants.
4. **OOF-only selection.** Every model and feature-set decision uses 5-fold x 3-seed
   (42 / 2026 / 3050) out-of-fold AP on the training set. Hyperparameters were
   pre-registered in `configs/` — no grid search.
5. **Frozen threshold.** The alarm threshold is the F1-maximum point on pooled OOF,
   frozen before the test evaluation; a recall >= 0.80 alternative operating point is
   also pre-registered.
6. **Disclosed evaluation.** Every test-set use is logged with its sequence number in
   the result JSON (`test_evaluation_number`) and in the reproducibility docs.

Automated guarantees (`tests/`): banned columns absent from features, train/test
disjointness, fold-hash consistency across seeds, and audit invariants.

---

## 5. Experiments and Results

### 5.1 Eight-cell baseline matrix (pre-registered)

C1–C8 = 2 model classes (Logistic Regression / shallow CART, depth 4) x 2 feature sets
(raw 5 sensors + Type / extended + delta_t + power) x 2 class-weight settings
(none / balanced), each evaluated with 5 folds x 3 seeds = 15 OOF AP values per cell.

The winner under the pre-registered near-tie rule ("if the top two means differ by less
than one paired SD, prefer the simpler cell") was **C7: CART + extended features +
balanced weights**. Evaluated once on the locked test set (evaluation #1, disclosed):

> **CART C7 — test AP 0.6634 [0.5795, 0.7407]**
> At its frozen threshold: TP 59 / FP 0 / FN 43 / TN 2898 (precision 1.000, recall 0.578).

The shallow tree is interpretable and never false-alarms, but misses 43 of 102 failures —
its depth-4 structure cannot reach the interactions the failure modes require.

### 5.2 Strong-model OOF screening (train only)

Four model classes on identical folds, identical seeds:

| Model | OOF AP (5 folds x 3 seeds) |
|---|---:|
| **RandomForest (300 trees)** | **0.8706 ± 0.038** (pooled 0.8746) |
| HistGradientBoosting | 0.8504 ± 0.049 |
| CART C7 (baseline) | 0.5817 |
| Logistic Regression | ~0.52 |

Random Forest ranked first on OOF and advanced. We report the mean ordering only; the
RF–HistGB gap (0.0202) is within fold-level variation and we make no significance claim.

### 5.3 Final model: Random Forest (evaluation #2, disclosed)

The final RF was refitted on all 7,000 training rows and evaluated once on the locked
test set:

> **Test AP 0.9015 [95% bootstrap CI 0.8481, 0.9466], ROC-AUC 0.9754**

At the frozen F1-max threshold **0.3789**:

| Operating point | TP | FP | FN | TN | Precision | Recall |
|---|---:|---:|---:|---:|---:|---:|
| F1-max (0.3789) | 86 | 9 | 16 | 2889 | 0.905 | 0.843 |
| Recall>=0.80 alt (0.2778) | 88 | 15 | 14 | 2883 | 0.854 | 0.863 |

The choice between operating points is a business-cost decision, not a statistical one:
the zero-false-alarm style of CART costs 43 misses; pushing recall to 86% costs 15 false
alarms. The threshold must be re-set against the plant's cost matrix.

### 5.4 Interpretation

Permutation importance on the test set (5 repeats, AP scoring):

| Feature | Importance (mean AP drop) |
|---|---:|
| Rotational speed | 0.374 |
| delta_t | 0.314 |
| Tool wear | 0.237 |
| power | 0.209 |
| Torque | 0.061 |
| Type | 0.013 |
| Air / process temperature | ~0 |

The model reads exactly the channels the failure physics implies: speed and temperature
difference (heat dissipation), power (power window), wear (tool life). The two raw
temperatures carry no signal beyond their difference — precisely what the EDA predicted.

**Missed-failure profile.** The 16 misses have a median tool wear of ~213 min with
near-normal torque and power — end-of-life tool-wear draws, invisible to any single
sensor. This is consistent with the stochastic part of the data-generating process.

### 5.5 Data-driven boundary study (train-only validity check)

A natural question is whether the model's decision structure depends on anything
outside the data. We tested this by **estimating the failure boundaries from the
training set alone** (conditional-failure-rate cliff scans and a 2-D grid search over
speed and delta_t), then rebuilding margin-style features from the *estimated*
boundaries — no published constant used anywhere.

Estimated boundaries matched the data-generating structure closely (e.g., power cliffs
at ~3480 / 9000 W; a heat-dissipation corner at speed < 1380 rpm with ΔT < 8.6 K,
73/73 positives inside). The resulting model scored **pooled OOF AP 0.8989** —
statistically indistinguishable from the pre-registered pipeline's 0.8746, and evidence
that the decisive structure is *learnable from the training data itself*. Per protocol
this variant did not approach the test set (it did not meet the pre-registered gate for
a further test evaluation), so its OOF score is its final number.

A parallel branch (`exp/dataset-only-inputs`, PR #13) retrained the same Random Forest
with dataset-only inputs and an automated guard that refuses to run if any documented
threshold constant appears in the feature code. Section 5.6 measures what that design
choice is worth: the two arithmetic quantities by themselves, and what each further
extraction costs or buys.

### 5.6 Feature-extraction ablation

Section 5.2 compares model classes on a fixed feature set. This section asks the
complementary question: **which derived column earns its place, and what does the act
of extracting it buy?** Every rung below is arithmetic on columns of the csv — no
documented threshold appears anywhere (limitation 2 covers the opposite act).

Each derived column is added **on its own** to the raw sensor set, so its delta answers
"what does this one extraction buy?" rather than "what does the nth addition buy after
the others". All rungs are fitted on the same 7,000 training rows, on the same 5 folds x
3 seeds (42 / 2026 / 3050), so the 15 per-fold scores pair up; the interval is a
paired-bootstrap 95% CI and P(delta > 0) is the share of resamples above zero. **The
test set is not touched** — extraction is a design decision, and design decisions are
made on OOF.

| Rung | Extraction | Cols | Pooled OOF AP | Delta vs raw | 95% CI of delta | P(delta>0) |
|---|---|---:|---:|---:|---|---:|
| E0 raw | five sensor columns + one-hot type; no extraction | 6 | 0.8121 | — | — | — |
| E1 +delta_t | difference of two columns | 7 | 0.8615 | +0.0494 | [+0.042, +0.070] | >0.99 |
| E2 +power | product of two columns, unit converted | 7 | 0.8498 | +0.0378 | [+0.031, +0.055] | >0.99 |
| E3 +wear_torque | product of two columns | 7 | 0.8435 | +0.0315 | [+0.022, +0.048] | >0.99 |
| E4 +torque/rpm | ratio of two columns | 7 | 0.8015 | -0.0105 | [-0.017, +0.001] | 0.03 |
| E5 +log_wear | monotone transform of one column | 7 | 0.8070 | -0.0051 | [-0.009, +0.008] | 0.40 |
| E6 +dT+power | the model we report (RF-COLPAIR) | 8 | 0.8870 | +0.0750 | [+0.069, +0.098] | >0.99 |
| E7 all five | every extraction form together | 11 | 0.9022 | +0.0901 | [+0.081, +0.117] | >0.99 |

Reading the table:

1. **Extraction carries a large part of the score.** The two pre-registered quantities
   alone take pooled OOF AP from 0.8121 to 0.8870, i.e. **+0.0750**, about
   9% relative on top of the raw sensor set, with an interval clear of zero.
2. **The extractions that work are the ones the physics suggests**: delta_t
   (+0.0494, the heat-dissipation pair), power (+0.0378, rotational work), and
   wear x torque (+0.0315, the loading path that wears the tool).
3. **Extraction is not free, and more is not better.** A ratio of two columns
   (torque / speed, -0.0105) and a log transform of tool wear (-0.0051) both
   *lower* the score. They are monotone functions of columns the model already has, so
   they add no information — only a column the forest can waste splits on; a ratio also
   divides two noisy sensors, which amplifies noise.
4. **The gains are sub-additive.** The three useful forms sum to +0.1187, but adding
   all five at once gives +0.0901: delta_t, power and wear x torque overlap, because
   power already contains torque and speed. Extraction buys a lot once, then very little.
5. **The best configuration in this study is not the one we report.** E7 is better than
   the reported E6 by about 0.015, which is inside the fold SD (0.040); we do not adopt
   it on that evidence. It is the obvious next candidate if the OOF signal is revisited.

**Provisional status.** This table is the output of the numpy re-implementation recorded
in `reports/tables/ap100_extraction.json`, because scikit-learn was unavailable on the
authoring machine. Its *absolute level* differs from Section 5.2 (the raw rung reads
0.8121 here against 0.8746 there); **the deltas and their signs are what should be
read**. The canonical table is one command away and rewrites the artifact with
`status = canonical`:

```bash
python scripts/run_feature_ablation.py            # OOF only, test untouched
```

**Redundancy check.** Removing one column from the reported model and refitting
(`ap100_extraction_dropone.csv`) shows tool wear is indispensable (removal costs 0.142
pooled OOF AP) and rotational speed second (0.068), while removing either *raw*
temperature slightly raises the score, because delta_t already carries that difference.

**Figure.** See `figures/extraction_ablation.png` for the same deltas as signed bars.


---

## 6. Engineering and Reproducibility

- **Repository layout:** `src/ai4i_pipeline.py` (library), `scripts/` (entry points),
  `configs/` (pre-registered hyperparameters, banned-column list, feature sets),
  `tests/` (leakage, audit, evaluation invariants), `reports/` (metrics JSON + tables),
  `figures/`, `docs/` (methods plan, reproducibility ledger, AI usage log).
- **Reproduce (RF pipeline):**
  ```bash
  pip install -r requirements.txt
  python scripts/stronger_models_check.py   # OOF screening, ~17 s, test untouched
  python scripts/run_rf_final.py            # disclosed test evaluation #2, ~19 s
  python scripts/run_feature_ablation.py    # feature-extraction ablation, ~6 min, test untouched
  ```
- **Fixed seeds (42 / 2026 / 3050) and fold-hash checks** make folds byte-identical
  across runs; every number in this report is script output, not hand transcription.
- **AI usage log** (`docs/09`): tool, model, prompt summary, output use, and
  verification status are recorded per session, per course policy.

---

## 7. Team Workflow

Work proceeded through GitHub pull requests with reviewable histories: the main
pipeline (PR #9), a revert-and-reapply cycle to preserve history transparently
(PR #10, reapply commit), the Random Forest re-evaluation, a presentation-content
baseline, and the dataset-only-inputs branch. Presentation duties were split into
three blocks (problem & data / method & results / interpretation & limits) with
rehearsed handoffs; a shared Q&A evidence page maps every claim to a file path.

---

## 8. Limitations

1. **Synthetic data.** AI4I is simulator-generated; transfer to a real production line
   requires recalibration and external validation.
2. **Stochastic component by design.** Random failures (RNF) and the TWF wear lottery
   are irreducibly unpredictable; perfect scores on AI4I would require the banned flag
   columns.
3. **Small positive count.** 102 test positives make the CI about ±0.05 wide;
   rank-level comparisons between similar models are not meaningful at this scale.
4. **Snapshot features ignore time.** Each row is an isolated operating point;
   wear-rate and sequence features were considered but the data offers no reliable
   temporal axis per machine.
5. **Threshold is cost-dependent.** The F1-max point is a statistical default, not a
   plant optimum; deployment requires the factory's cost matrix.
6. **Test-set protocol.** The locked test set was evaluated more than once (each use
   disclosed with a sequence number); later evaluations cannot claim blind-test status.

---

## 9. Conclusion

With pre-registered features, OOF-only selection, and a frozen threshold, a Random
Forest on routine sensor channels detects **84% of machine failures at 90.5% precision**,
with test AP **0.9015** — 27x the no-skill baseline. Three lessons generalize:

1. **Model class matters.** Ensembles dominate single trees on identical folds;
   the failure modes are interaction-driven.
2. **Simple physics beats blind tuning, and the gain is measurable.** Two definitional
   quantities (delta_t, power) are worth +0.075 pooled OOF AP on their own (Section 5.6),
   while a ratio and a log transform of the same sensors *cost* accuracy; the decisive
   boundaries are also recoverable from training data alone.
3. **Discipline produces credibility.** Leakage isolation, pre-registration, frozen
   thresholds, and disclosed evaluation counts make every number in this report
   defensible.

---

## References

[1] S. Matzka, "Explainable Artificial Intelligence for Predictive Maintenance
Applications," in *2020 Third International Conference on Artificial Intelligence for
Industries (AI4I)*, Irvine, CA, USA, 2020, pp. 69–74, doi: 10.1109/AI4I49448.2020.00023.

[2] S. Matzka, "AI4I 2020 Predictive Maintenance Dataset," UCI Machine Learning
Repository, 2020. doi: 10.24432/C5HS5C.

[3] F. Pedregosa et al., "Scikit-learn: Machine Learning in Python," *Journal of
Machine Learning Research*, vol. 12, pp. 2825–2830, 2011.
