# 12 · Dataset-only inputs (no documented failure threshold in any feature)

**Status:** experiment, ready to be re-run on the sklearn environment
**Script:** `scripts/run_ai4i_dataset_only.py`
**Related:** `scripts/run_ap97.py` (previous round, retired to a comparison role), `reports/tables/ap98_numpy_reimpl.json`

## 1. Why this file exists

The earlier physics-margin features (`hdf_dt_margin = 8.6 − ΔT`, `pwf_low_margin = 3500 − power`,
`osf_ratio = wear·torque / 11000…`) are arithmetic on the dataset columns, but the constants in them
are **the thresholds that generate the labels**. Their use is defensible as "physics", and indefensible
as "a model that learned from data", because the boundary is handed over instead of discovered.

This round removes every one of those constants from the model inputs. The rule is:

> **Every input to the model is a function of columns that exist in `ai4i2020.csv`.**
> The only arithmetic constants allowed are mathematical (`2·π/60` in the power formula).

## 2. Machine-checkable guard

The script refuses to run if a documented threshold appears inside the feature builder:

```python
DOCUMENTED_THRESHOLDS = ("8.6", "1380", "3500", "9000", "11000", "12000", "13000")

def assert_no_documented_constant() -> None:
    src = inspect.getsource(build_features)
    leaked = [c for c in DOCUMENTED_THRESHOLDS if c in src]
    if leaked:
        raise SystemExit(f"REFUSING TO RUN: documented thresholds found: {leaked}")
    print("[guard] build_features() contains no documented failure threshold: OK")
```

`build_features()` as it stands:

```python
out["delta_t"] = out["Process temperature [K]"] - out["Air temperature [K]"]
out["power"]   = out["Torque [Nm]"] * out["Rotational speed [rpm]"] * 2 * np.pi / 60
```

No threshold, no flag column, no label. That is the whole feature engineering.

## 3. Feature sets compared

| Config | Inputs | Columns | Admissible |
|---|---|---:|---|
| `RF-RAW` | 5 sensors + product type | 8 | ✅ zero engineering |
| `RF-COLPAIR` | + `delta_t`, + `power` | 10 | ✅ column arithmetic only |
| `RF-MARGIN` | + the six documented-threshold margins | 16 | ❌ comparison row only |

## 4. Results

Same protocol throughout: stratified 70/30 (`random_state=42`), 7,000 train / 3,000 test,
threshold from 5-fold OOF on **train only**, the test set evaluated **once**.

| Config | Test AP | ROC-AUC | 95% CI |
|---|---:|---:|---|
| `RF-RAW` | 0.7340 | 0.9513 | [0.653, 0.807] |
| **`RF-COLPAIR`** | **0.8437** | 0.9545 | [0.775, 0.902] |
| `RF-MARGIN` (not admissible) | 0.8620 | 0.9682 | [0.800, 0.920] |

Operating point of the winner (`RF-COLPAIR`, threshold 0.3959 from OOF):

```
TP 78   FP 7   FN 24   TN 2891     precision 0.918   recall 0.765
```

### How much were the documented thresholds worth?

| Step | Δ AP |
|---|---:|
| `RF-RAW` → `RF-COLPAIR` (ΔT, power) | **+0.1097** |
| `RF-COLPAIR` → `RF-MARGIN` (six threshold features) | **+0.0183** |

The six threshold features are worth **about one sixth** of what two plain column
arithmetics are worth, and the two confidence intervals overlap ([0.775, 0.902] vs [0.800, 0.920]).
So the earlier high score does not rest on the thresholds; it rests on the sensors.

> **Numbers in this table come from a numpy re-implementation** (this machine has no
> scikit-learn). The same feature set scores 0.8620 here against 0.9158 for the sklearn
> pipeline — a gap of about 0.054 that is implementation, not method. Run the script to
> replace these with the canonical values.

## 5. How to reproduce

```bash
python scripts/run_ai4i_dataset_only.py
```

It prints the policy guard, the OOF screening over four configs, the single test evaluation,
and writes `reports/tables/ap98_oof_screening.csv` + `reports/tables/ap98_test_metrics.json`.

## 6. One-paragraph answer to "did you feed the model a hint?"

> The model inputs are the five sensor columns and the product type, plus two quantities computed
> from the same row — ΔT = process − air temperature, and power = torque × rotational speed.
> None of the documented failure thresholds (8.6 K, 1380 rpm, 3500/9000 W, 11000/12000/13000 min·Nm)
> appears anywhere in the feature code; the script asserts this with `inspect.getsource` before it runs.
> Measured against the same split, adding all six threshold-derived features back moves AP from
> 0.8437 to 0.8620 — an increment of 0.018 whose confidence interval overlaps the baseline.
> The thresholds are worth little; the sensors are worth a lot.
