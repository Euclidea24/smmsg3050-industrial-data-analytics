# 12 · Dataset-only inputs (no documented failure threshold in any feature)

**Status:** experiment, executed on the sklearn environment
**Script:** `scripts/run_ai4i_dataset_only.py`
**Artifact:** `reports/tables/ap98_test_metrics.json`
**Related:** `scripts/run_ap97.py` (previous round, retired to a comparison role)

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

Protocol: 5-fold × 3-seed OOF on the 7,000 training rows; the test set is evaluated **once**, for the
OOF winner only; the threshold is the F1 maximum of the pooled OOF, frozen before that run.

| Config | Columns | OOF AP (5×3) | Test AP | 95% CI |
|---|---:|---|---|---|
| `RF-RAW` | 8 | 0.7726 (pooled 0.7773) | — not evaluated | — |
| **`RF-COLPAIR`** ← winner | 10 | **0.8706** | **0.9015** | [0.8481, 0.9466] |
| `RF-MARGIN` (not admissible) | 16 | 0.8971 (pooled 0.9004) | 0.9158 | [0.8625, 0.9575] |

Operating point of the winner at the frozen threshold **0.3789**:

```
TP 86   FP 9   FN 16   TN 2889     precision 0.9053   recall 0.8431
```

### What the six documented thresholds are worth

| Comparison | OOF AP | Test AP |
|---|---:|---:|
| `RF-COLPAIR` → `RF-MARGIN` | **+0.0258** | **+0.0143** |

Both increments sit inside the fold-level SD (0.034–0.038) and inside the test confidence interval,
so they are not claimed as an improvement.

### Note on the interim numbers

An earlier revision of this file quoted **0.8437 / 0.8620** for the two configs. Those came from a
**numpy re-implementation** used while scikit-learn was unavailable; they are **superseded** by the
sklearn run above and are not comparable in absolute value. The ranking and the sign of the increments
were the same, which is why they were useful as an interim signal.

### Note on what is actually new here

`RF-COLPAIR` is exactly the feature set of the earlier plain-RF baseline, so its AP is unchanged at
**0.9015**. The contribution of this round is the **policy plus the guard**, not a higher score —
and that is the honest way to report it.

## 5. How to reproduce

```bash
python scripts/run_ai4i_dataset_only.py
```

It prints the policy guard, the OOF screening, the single test evaluation, and writes
`reports/tables/ap98_oof_screening.csv` + `reports/tables/ap98_test_metrics.json`.

## 6. One-paragraph answer to "did you feed the model a hint?"

> The model inputs are the five sensor columns and the product type, plus two quantities computed
> from the same row — ΔT = process − air temperature, and power = torque × rotational speed. Without
> any documented threshold, AP is 0.9015. Adding all six threshold-derived features back moves AP to
> 0.9158 — an increment of 0.0143 whose confidence interval overlaps the baseline, so we do not count
> it as an improvement. The thresholds are worth little; the sensors are worth a lot.
