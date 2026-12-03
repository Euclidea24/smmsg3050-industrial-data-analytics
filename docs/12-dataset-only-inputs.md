# 12 · Dataset-only inputs (no documented failure threshold in any feature)

**Status:** experiment, executed on the scikit-learn environment
**Script:** `scripts/run_ai4i_dataset_only.py`
**Artifact:** `reports/tables/ap98_test_metrics.json` — **curated, see §9**
**Related:** `scripts/run_ap97.py` (previous round, retired to a comparison role)
**Revision note:** rewritten after the PR #13 audit; the response is tabulated in §11.

## 1. Why this file exists

The earlier physics-margin features (`hdf_dt_margin = 8.6 - ΔT`, `pwf_low_margin = 3500 - power`,
`osf_ratio = wear·torque / 11000...`) are arithmetic on the dataset columns, but the constants in them
are **the thresholds that generate the labels**. Their use is defensible as "physics" and indefensible
as "a model that learned from data", because the boundary is handed over instead of discovered.

This round removes every one of those constants from the model inputs. The rule is:

> **Every input to the model is a function of columns that exist in `ai4i2020.csv`.**
> The only arithmetic constants allowed are mathematical (`2*pi/60` in the power formula).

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

**Scope of the guard — read this before quoting it.** The check inspects **`build_features()` only**.
A documented constant added to `CONFIGS`, to `PAIR_NUM`, or to any other helper would *not* be caught.
What the guard buys is that the one function which creates columns cannot silently grow a threshold.
The rest of the defence is the banned-column assertion below, plus the fact that `CONFIGS` is four
lines long and is meant to be read in review.

```python
for col in BANNED_COLUMNS:
    assert col not in RAW_NUM + PAIR_NUM + CAT
```

## 3. Feature sets compared

The script defines **four** configurations. A fifth row (`RF-MARGIN`) appears in the results table as
an off-policy comparison only: it is *not* a configuration of this script, because its inputs are the
inadmissible margins.

| Config | Inputs | Columns | Admissible |
|---|---|---:|---|
| `RF-RAW` | 5 sensors + product type | 8 | yes — zero engineering |
| `RF-COLPAIR` | + `delta_t`, + `power` | 10 | yes — column arithmetic only |
| `RF-COLPAIR-balanced` | same inputs, `class_weight="balanced_subsample"` | 10 | yes — a weighting variant, not a new feature |
| `RF-COLPAIR-deep` | same inputs, `max_features=0.5` | 10 | yes — a capacity check |
| `RF-MARGIN` | + the six documented-threshold margins | 16 | **no** — comparison row only |

## 4. Results

Protocol: 5-fold x 3-seed OOF on the 7,000 training rows. The test set is read **once per script
run**, and each read carries a sequence number; this run is **evaluation #4** in the project ledger
(§6). The threshold is the F1 maximum of the pooled OOF, frozen before that read.

| Config | Cols | OOF AP mean | OOF AP pooled | Test AP | 95% CI | Where the number came from |
|---|---:|---|---:|---|---|---|
| `RF-RAW` | 8 | 0.7726 | 0.7773 | — not evaluated | — | train-only run |
| **`RF-COLPAIR`** ← winner | 10 | **0.8706** | **0.8746** | **0.9015** | [0.8481, 0.9466] | eval #2, reproduced as #4 |
| `RF-COLPAIR-balanced` | 10 | 0.8557 | 0.8627 | — | — | train-only run |
| `RF-COLPAIR-deep` | 10 | 0.8686 | 0.8745 | — | — | train-only run |
| `RF-MARGIN` (not admissible) | 16 | 0.8971 | 0.9004 | 0.9158 | [0.8625, 0.9575] | **eval #3, carried over — not re-run here** |

Two things in that table are easy to misread, so they are stated rather than footnoted:

1. **The `RF-MARGIN` test number is not from this round.** It is evaluation #3 (PR #11 /
   `ap97_test_metrics.json`), quoted so that the reader can see what the documented thresholds were
   worth. This script never fits that configuration.
2. **The winner wins by 0.0001 pooled.** `RF-COLPAIR` 0.8746 pooled against `RF-COLPAIR-deep`
   0.8745 (mean: 0.8706 against 0.8686). The selection rule is therefore stated explicitly: the top
   two are indistinguishable, so the tie is broken by **keeping the library defaults**
   (`max_features="sqrt"` rather than 0.5), not by a score difference. Anyone quoting "the winner"
   should quote the rule, not the margin.

Operating point of the winner at the frozen threshold **0.3789**:

```
TP 86   FP 9   FN 16   TN 2889     precision 0.9053   recall 0.8431
```

## 5. What the six documented thresholds are worth

Both aggregations are given, because they answer slightly different questions and differ by 0.0007 —
enough to confuse a reader who recomputes from one column and compares against the other.

| Comparison | OOF AP mean | OOF AP pooled | Test AP |
|---|---:|---:|---:|
| `RF-COLPAIR` → `RF-MARGIN` | **+0.0265** | **+0.0258** | **+0.0143** |

**How to read the increment, and how not to.** The increment is not claimed as an improvement, but the
reason matters:

- The test confidence intervals overlap ([0.848, 0.947] against [0.863, 0.958]), and **no formal
  paired test was run on the test set**. That is the honest statement: no significant difference was
  established there.
- "The increment is smaller than the fold SD (0.034–0.038)" is a **descriptive** comparison, not a
  significance test, and should not be read as one.
- A later, separate ablation (PR #11 §5.6, numpy forest) ran a paired bootstrap on OOF scores and
  found the increment **detectable in sign** (95% CI +0.015 to +0.038). So the accurate position is
  not "there is no effect". It is: **the effect is real, small, invisible on the test set at this
  sample size, and inadmissible by policy**.
- The policy argument stands on its own: the six features embed the label-generating constants, so
  they cannot be model inputs whatever they are worth.

## 6. Test-set use ledger

A *use* is one read of the 3,000 held-out rows. Full ledger:

| # | Model | Artifact | AP |
|---:|---|---|---:|
| 1 | CART C7 | `reports/tables/ai4i_test_metrics.json` | 0.6634 |
| 2 | RF (`RF-COLPAIR` specification) | `reports/tables/rf_test_metrics.json` | 0.9015 |
| 3 | `RF-MARGIN` | `reports/tables/ap97_test_metrics.json` | 0.9158 |
| **4** | **`RF-COLPAIR`, re-run under the dataset-only policy** | **this PR** | **0.9015** (reproduces #2) |
| — | permutation importance | inside the #2 script run | ranks features, selects nothing |

**Disclosure of the interim numpy reads.** While scikit-learn was unavailable on the authoring
machine, a numpy re-implementation scored three configurations on the test set (`RF-RAW` 0.7340,
`RF-COLPAIR` 0.8437, `RF-MARGIN` 0.8620). Those reads informed **no** decision — they existed to
confirm the shape of the result before the canonical run was available — and the numbers are
superseded and no longer stored. They are disclosed here rather than counted as evaluations, so that
a later reader does not have to reconstruct this from git history.

When this branch merges, row 4 and the numpy disclosure belong in `docs/08-reproducibility.md`;
that file is maintained on PR #11's branch and is still an empty draft on this one.

## 7. What is actually new here

`RF-COLPAIR` is exactly the feature set of the earlier plain-RF baseline, so its AP is unchanged at
**0.9015**. The contribution of this round is the **policy plus the guard**, not a higher score.

## 8. How to reproduce

```bash
python scripts/run_ai4i_dataset_only.py            # four configs, OOF only, test untouched
python scripts/run_ai4i_dataset_only.py --test     # + one disclosed test evaluation (winner only)
```

Without `--test` the script never calls `predict_proba` on the held-out rows; with it, the run prints
its evaluation number and writes that number into the artifact.

**`ap98_oof_screening.csv` is not committed.** The script writes it, but the run that produced these
numbers happened on another machine and the file was not carried back. Regenerate it with the command
above; the same numbers are embedded in `ap98_test_metrics.json` (§9).

## 9. Artifact provenance

| Field | Source |
|---|---|
| `RF-COLPAIR` OOF mean/pooled, test AP, CI, confusion | scikit-learn execution of `run_ai4i_dataset_only.py` |
| `RF-RAW` / `-balanced` / `-deep` OOF mean and pooled | independent **train-only** OOF re-run by the PR reviewer (2026-12-03), same folds and seeds |
| `RF-MARGIN` OOF and test | `ap97_test_metrics.json` (evaluation #3), carried over |
| `increments` | arithmetic on the rows above |

The JSON marks itself `"status": "curated"` for exactly this reason: it was assembled by hand because
the authoring machine has no scikit-learn, and it is **not** a byte-for-byte dump of the script. A run
of the script replaces it.

## 10. One-paragraph answer to "did you feed the model a hint?"

> The model inputs are the five sensor columns and the product type, plus two quantities computed
> from the same row — ΔT = process − air temperature, and power = torque x rotational speed. Without
> any documented threshold, test AP is 0.9015, which reproduces the plain-RF baseline exactly. Adding
> all six threshold-derived features moves test AP to 0.9158 — an increment of 0.0143 whose
> confidence interval overlaps the baseline, so we do not count it as an improvement — and those
> features are excluded by policy in any case, because their constants generate the labels. The
> thresholds are worth little; the sensors are worth a lot.

## 11. What changed in this revision (audit response)

| Audit finding | Resolution |
|---|---|
| "evaluated once" contradicted by the `RF-MARGIN` test row | §4 now says "once per run", gives the sequence number, and labels that row "carried over — not re-run here" |
| JSON said project 3 while this run is the 4th read | §6 ledger; JSON `test_evaluation_number: 4` with `previous_evaluations` |
| the interim numpy round scored the test set undisclosed | §6 paragraph "Disclosure of the interim numpy reads" |
| the JSON could not have come from the current script | JSON `"status": "curated"` plus per-field provenance (§9); `screening` now holds the script's four configs and the labelled comparison row |
| `ap98_oof_screening.csv` missing | §8 states it is not committed and how to regenerate it |
| `+0.0258` was pooled while the table showed means | §5 gives both aggregations (mean +0.0265, pooled +0.0258) |
| the `RF-COLPAIR-deep` near-tie was hidden | §4 row plus the explicit tie-break rule; the script comment is corrected |
| "inside the test CI" used as if it were a test | §5 rewritten: CI overlap and no formal paired test; the descriptive nature of the fold-SD comparison is stated |
| the guard's scope was overstated | §2 now says it checks `build_features()` only, and names the rest of the defence |
