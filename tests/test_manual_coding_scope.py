"""人工編碼草案的 coding_scope 必須對得上 core 的欄位定義。"""
from pathlib import Path

import yaml

CB = yaml.safe_load((Path(__file__).resolve().parents[1] / "codebook/manual_coding_v0.2_draft.yaml").read_text(encoding="utf-8"))
CORE = {k: v for sec in CB["core"].values() for k, v in sec.items()}


def test_scope_fields_are_defined():
    names = [f for group in CB["coding_scope"].values() for f in group]
    assert len(names) == len(set(names))
    assert set(names) <= set(CORE)


def test_options_are_text_and_gaps_are_separate():
    options = [v for f in CORE.values() if isinstance(f, list) for v in f]
    assert not any(isinstance(v, bool) for v in options)  # yes／no 沒有被讀成 True／False
    for f in ("nonsig_interpretation", "magnitude_interpreted"):
        assert {"NA", "not_discussed", "cannot_judge"} <= set(CORE[f])
