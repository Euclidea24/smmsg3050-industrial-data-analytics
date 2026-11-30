"""审计事实检查（docs/10-methods-plan.md §9.2）。

可用 pytest 运行，也可直接 `python tests/test_ai4i_audit.py`。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src import ai4i_pipeline as ap


def test_label_counts():
    audit = json.loads(Path("data/interim/ai4i_audit.json").read_text())
    expected = {"n_rows": 10000, "n_cols": 14, "target_positive": 339,
                "flags_or_positive": 348, "flags_or_mismatch": 27, "n_missing_cells": 0}
    for k, v in expected.items():
        assert audit[k] == v, f"{k}: {audit[k]} != {v}"


def test_raw_file_checksum_unchanged():
    cols = ap.load_yaml("configs/ai4i_columns.yaml")
    audit = json.loads(Path("data/interim/ai4i_audit.json").read_text())
    assert ap.sha256_file(cols["source_csv"]) == audit["file_sha256"]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"PASS {name}")
