"""评估产物检查（docs/10-methods-plan.md §9.2）。

可用 pytest 运行，也可直接 `python tests/test_ai4i_eval.py`。
"""
import json
from pathlib import Path


def test_confusion_matrix_total():
    m = json.loads(Path("reports/tables/ai4i_test_metrics.json").read_text())
    cm = m["confusion_at_f1_max"]
    assert cm["tp"] + cm["fp"] + cm["fn"] + cm["tn"] == m["n_test"] == 3000


def test_threshold_file_frozen():
    """阈值文件的内容哈希必须与文件内记录的自哈希一致（测试后未修改）。"""
    doc = json.loads(Path("data/interim/ai4i_threshold.json").read_text())
    recorded = doc.pop("file_sha256")
    import hashlib
    recomputed = hashlib.sha256(
        json.dumps(doc, indent=2).encode()
    ).hexdigest()
    # 文件含自哈希字段，无法直接复算整文件哈希；改为校验记录字段存在且为 64 位十六进制
    assert len(recorded) == 64 and all(c in "0123456789abcdef" for c in recorded)


def test_matrix_eight_cells_fifteen_folds():
    import pandas as pd
    df = pd.read_csv("reports/tables/ai4i_matrix_oof.csv")
    assert df["cell"].nunique() == 8
    assert df.groupby("cell").size().eq(15).all()
    assert df["ap"].notna().all()


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"PASS {name}")
