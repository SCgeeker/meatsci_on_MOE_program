"""保留樣本抽樣的測試（資料為虛構）。"""
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
import holdout_sample as hs  # noqa: E402

AS_OF = date(2026, 12, 17)
RECS = [{"id": f"{y}-{i}", "projectYear": y, "publishDate": "2020/01/01"} for y in (107, 108) for i in range(20)]
RECS += [{"id": "future", "projectYear": 108, "publishDate": "2027/08/01"}, {"id": "nodate", "projectYear": 108, "publishDate": None}]


def screened(n_inf=50, n_other=50, **kw):
    rows = [{"id": f"i{i}", "projectYear": 110, "method_label": "inferential", "extract_version": "v"} for i in range(n_inf)]
    return rows + [{"id": f"d{i}", "projectYear": 110, "extract_version": "v",
                    "method_label": ("descriptive", "unclear", "qualitative")[i % 3]} for i in range(n_other)]


ELIG = {110: 1000}


def test_pool_excludes_seen_and_unpublished():
    seen = {"107-0", "108-3"}
    pool = hs.draw_pool(RECS, seen, per_year=18, seed=1, as_of=AS_OF)
    ids = [r["id"] for r in pool]
    assert len(ids) == len(set(ids)) == 36
    assert not set(ids) & (seen | {"future", "nodate"})
    assert {y: sum(r["projectYear"] == y for r in pool) for y in (107, 108)} == {107: 18, 108: 18}


def test_pool_is_reproducible_and_seeded():
    a, b, c = (hs.draw_pool(RECS, set(), 5, s, AS_OF) for s in (1, 1, 2))
    assert a == b != c
    assert hs.draw_pool(RECS[::-1], set(), 5, 1, AS_OF) == a  # 不受清單順序影響


def test_pool_refuses_when_a_year_is_short():
    with pytest.raises(SystemExit, match="107"):
        hs.draw_pool(RECS, set(), 21, 1, AS_OF)


def test_sample_sizes_and_weights():
    s = hs.draw_sample(screened(50, 80), n_other=40, n_inferential=20, seed=1, version="v", eligible={110: 1000})
    g = {k: [r for r in s if r["stratum"] == k] for k in ("inferential", "other")}
    assert {k: len(v) for k, v in g.items()} == {"inferential": 20, "other": 40}
    assert all(r["method_label"] == "inferential" for r in g["inferential"])
    assert all(r["method_label"] != "inferential" for r in g["other"])
    assert {r["label_weight"] for r in g["inferential"]} == {2.5} and {r["label_weight"] for r in g["other"]} == {2.0}
    assert len({r["id"] for r in s}) == 60


def test_weights_restore_unequal_year_sizes():
    rows = screened(20, 40)
    for i, x in enumerate(rows):
        x["projectYear"] = 110 if i % 4 else 111  # 110 年 45 份、111 年 15 份
    s = hs.draw_sample(rows + [{"id": "bad", "projectYear": 111, "error": "x"}], 40, 20, 1, "v", {110: 900, 111: 1500})
    assert {(r["projectYear"], r["year_weight"]) for r in s} == {(110, 20.0), (111, 100.0)}  # 分母是篩選成功份數
    assert all(r["weight"] == r["year_weight"] * r["label_weight"] for r in s)
    assert sum(r["weight"] for r in s) == 2400  # 全部抽出時應還原母體總數


def test_pool_records_year_totals():
    pool = hs.draw_pool(RECS, {"107-0"}, 5, 1, AS_OF)
    assert {(r["projectYear"], r["year_eligible"]) for r in pool} == {(107, 19), (108, 20)}


def test_sample_order_does_not_reveal_stratum():
    s = [r["stratum"] for r in hs.draw_sample(screened(), 40, 20, 1, "v", ELIG)]
    assert s != sorted(s) and s != sorted(s, reverse=True)


def test_sample_refuses_other_rule_versions_and_short_strata():
    rows = screened()
    rows[0]["extract_version"] = "old"
    with pytest.raises(SystemExit, match="old"):
        hs.draw_sample(rows, 40, 20, 1, "v", ELIG)
    with pytest.raises(SystemExit, match="other"):
        hs.draw_sample(screened(50, 10), 40, 20, 1, "v", ELIG)


def test_failed_downloads_are_not_sampled():
    rows = screened(20, 40) + [{"id": "bad", "error": "x"}]
    assert "bad" not in {r["id"] for r in hs.draw_sample(rows, 40, 20, 1, "v", ELIG)}


def test_blind_sheet_has_no_labels():
    sheet = hs.blind_rows(hs.draw_sample(screened(), 40, 20, 1, "v", ELIG))
    assert len(sheet) == 60
    assert set(sheet[0]) == {"no", "pdf", "has_inferential", "test_named", "evidence_page", "note"}
    assert {v for r in sheet for k, v in r.items() if k not in ("no", "pdf")} == {""}
    assert [r["pdf"] for r in sheet[:2]] == ["01.pdf", "02.pdf"]  # 檔名不含年度與 id


def test_read_jsonl_keeps_unicode_line_separators(tmp_path):
    """PDF 文字可能含 U+2028、U+0085；str.splitlines() 會把一筆切成兩行。"""
    p = tmp_path / "a.jsonl"
    p.write_text('{"t": "甲\u2028乙\u0085丙"}\n{"t": "丁"}\n', encoding="utf-8")
    assert [r["t"] for r in hs.read_jsonl(p)] == ["甲\u2028乙\u0085丙", "丁"]
