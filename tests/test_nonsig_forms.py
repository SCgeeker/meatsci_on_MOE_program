import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
import nonsig_forms_rap_check as nf  # noqa: E402


def test_items_are_well_formed():
    ids = [i for i, _, _, _ in nf.ITEMS]
    assert len(ids) == len(set(ids))
    for _, typ, sentence, gold in nf.ITEMS:
        assert typ in ("core", "boundary") and gold in nf.FORMS
        assert re.search(r"p\s*[=>]\s*\.\d+", sentence)  # 每句都有一個不顯著的 p 值
    assert {g for _, t, _, g in nf.ITEMS if t == "core"} == set(nf.FORMS)


def test_significance_items_keep_the_word_and_absence_items_do_not():
    for item, typ, sentence, gold in nf.ITEMS:
        if item.startswith("m"):  # 混合句另有顯著或不顯著的結果
            continue
        if typ == "core" and gold in ("absence", "not_found", "none"):
            assert "顯著" not in sentence, sentence
        if typ == "core" and gold == "significance":
            assert "顯著" in sentence


def test_parse_checks_form_and_verbatim_quote():
    s = "兩組後測成績沒有差異（t(58) = 1.02，p = .312）。"
    assert nf.parse(json.dumps({"quote": "沒有差異", "claim_form": "absence"}), s) == ("absence", True)
    assert nf.parse(json.dumps({"quote": "並無差異", "claim_form": "absence"}), s) == ("absence", False)
    assert nf.parse(json.dumps({"quote": "沒有差異", "claim_form": "other"}), s) == ("", True)
    assert nf.parse("不是 JSON", s) == ("", False)


def test_summarise_counts():
    rows = []
    for rep in (1, 2):
        for item, typ, _, gold in nf.ITEMS:
            wrong = item == "a1" and rep == 2
            rows.append({"model": "m", "rep": rep, "item": item, "type": typ, "gold": gold,
                         "form": "not_found" if wrong else gold, "quote_ok": 1})
    md = nf.summarise(rows)
    n_core = sum(t == "core" for _, t, _, _ in nf.ITEMS)
    assert f"| m | {len(rows)}/{len(rows)} | {2 * n_core - 1}/{2 * n_core} | {2 * n_core}/{2 * n_core} |" in md
    assert f"{len(nf.ITEMS) - 1}/{len(nf.ITEMS)}" in md and "absence → not_found：1" in md
