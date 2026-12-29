"""資料核對、方法分布與抽樣的測試（虛構資料，期望值為手算）。"""
import random
import sys
from collections import Counter
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
import corpus_tables as ct  # noqa: E402
import pilot_sample as ps  # noqa: E402


def rec(i, pub="2026/01/01", **k):
    return {"id": i, "publishDate": pub, **k}


def screened(i, label="inferential", year=112, domain="工程", **k):
    return {"id": i, "projectYear": year, "totalYear": 1, "domainName": domain, "schoolType": "公立大學", "schoolName": "甲校",
            "teacherName": "某人", "projectName": "機密題目", "method_label": label, "inferential_basis": "method",
            "sha256": "ab", "fetched_at": "2026-12-28T10:00:00+08:00", **k}


def corpus(n=400):
    rng = random.Random(1)
    return {f"id{k:04d}": screened(f"id{k:04d}", rng.choice(ct.LABELS[:3]), rng.choice(range(107, 115)),
                                   rng.choice(["工程", "通識(含體育)-體育課程", "教育"])) for k in range(n)}


def test_latest_prefers_last_success():
    out = ct.latest([{"id": "a", "error": "x"}, {"id": "a", "v": 1}, {"id": "a", "error": "y"}, {"id": "b", "error": "1"}, {"id": "b", "error": "2"}])
    assert out == {"a": {"id": "a", "v": 1}, "b": {"id": "b", "error": "2"}}


def test_reconcile_places_every_record_once():
    recs = [rec("ok"), rec("bad"), rec("later", "2027/01/01"), rec("nodate", None), rec("missed"), rec("ok")]
    tally, odd = ct.reconcile(recs, {"ok": {}, "bad": {"error": "404"}, "extra": {}}, date(2026, 12, 28))
    assert tally == {"成功": 1, "失敗": 1, "公開日未到": 1, "沒有可用的公開日": 1, "已公開但沒有篩選紀錄": 1, "清單重複的 id": 1, "有篩選紀錄但不在清單": 1}
    assert odd["沒有可用的公開日"] == ["nodate"] and "成功" not in odd


def test_analysis_rows_drop_names_and_failures():
    rows = ct.analysis_rows({"a": screened("a"), "b": screened("b"), "c": {"id": "c", "error": "x"}})
    assert len(rows) == 2 and rows[0]["pi_key"] == rows[1]["pi_key"]
    assert not {"某人", "甲校", "機密題目"} & {str(v) for r in rows for v in r.values()}


@pytest.mark.parametrize("y,t,v", [(107, 1, "y107"), (110, 1, "y108_110"), (113, 1, "y111_113"), (113, 2, "y114"), (114, 1, "y114")])
def test_template_version(y, t, v):
    assert ct.template_version(y, t) == v


def test_error_rates_are_weighted():
    rows = [{"stratum": "inferential", "human": h, "weight": w} for h, w in (("有", 1), ("有", 1), ("沒有", 2), ("無法判斷", 9))]
    rows += [{"stratum": "other", "human": h, "weight": 1} for h in ("有", "沒有", "沒有", "沒有")]
    e = ct.error_rates(rows)
    assert e["inferential"] == pytest.approx((0.5, 16 / 6, 3)) and e["other"] == pytest.approx((0.25, 4, 4))


def test_correction_and_tipping_point():
    assert ct.corrected(60, 40, 0.1, 0.05) == pytest.approx(0.56)
    assert ct.tipping_fp(60, 40, 0.05, 0.56) == pytest.approx(0.1)
    assert ct.tipping_fp(10, 90, 0.0, 0.5) is None


def test_small_groups_are_merged():
    rows = [{"k": "大"}] * 12 + [{"k": "小1"}] * 6 + [{"k": "小2"}] * 5
    assert [(k, len(v)) for k, v in ct.group(rows, "k")] == [("大", 12), (ct.MERGED, 11)]


def test_report_has_no_ids_or_names():
    rows = ct.analysis_rows(corpus())
    e = {"inferential": (0.13, 18.0, 19), "other": (0.03, 30.0, 38)}
    md = ct.report(rows, Counter({"成功": 400}), {"盲評": e}, date(2026, 12, 28))
    assert "id0" not in md and "甲校" not in md and "| 107 |" in md and "通識(含體育) |" in md


def test_other_school_types_are_pooled_without_names():
    sc = {f"a{k}": screened(f"a{k}") for k in range(30)} | {f"p{k}": screened(f"p{k}", schoolType="私立技專校院") for k in range(12)}
    sc |= {f"r{k}": screened(f"r{k}", "descriptive", schoolType="私立宗教研修學院", schoolName="乙學院") for k in range(4)}
    sc |= {f"o{k}": screened(f"o{k}", schoolType="軍警校院", schoolName="丙大學") for k in range(12)}
    rows = ct.analysis_rows(sc)
    md = ct.report(rows, Counter({"成功": 58}), {"盲評": {"inferential": (0.1, 18.0, 19), "other": (0.03, 30.0, 38)}}, date(2026, 12, 28))
    part = [l for l in md.split("## 依學校類型")[1].split("## 依範本版本")[0].splitlines() if l.startswith("| ")][1:]
    assert [l.split(" | ")[0] for l in part] == ["| 公立大學", "| 私立技專校院", "| 其他"]
    assert part[-1].startswith("| 其他 | 16 | 75.0% | 25.0% |")
    assert not any(x in md for x in ("乙學院", "丙大學", "軍警", "宗教"))
    assert {r["school_type"] for r in rows} >= {"軍警校院", "私立宗教研修學院"}  # 分析表保留原始類型


def test_systematic_sample_is_reproducible_and_spread():
    rows = ct.analysis_rows(corpus())
    s = ps.systematic(rows, 60, 5)
    assert s == ps.systematic(list(reversed(rows)), 60, 5) and len({r["id"] for r in s}) == 60
    pop, got = Counter(r["year"] for r in rows), Counter(r["year"] for r in s)
    assert all(abs(got[y] - pop[y] * 60 / 400) < 1 + 1e-9 for y in pop)


def test_coding_sheet_prefills_background_only():
    cb = {"transparency_values": {"explicit": "", "NA": ""},
          "core": {"report_meta": {"year": "計畫年度", "project_id": "編號"}, "reporting": {"tails": "transparency_values", "x": ["yes", "no"]}},
          "branches": {"b1": {"fields": {"model": ["m"]}}, "b2": {"fields": {"model": ["n"]}}, "b3": {"fields": {}}}}
    f = ps.coding_fields(cb)
    assert [x["field"] for x in f] == ["year", "project_id", "tails", "tails__page", "tails__quote", "x", "b1.model", "b2.model"]
    s = ps.coding_sheet(ct.analysis_rows({"a": screened("a")}), f, {"a": "MOE-1"})[0]
    assert s["year"] == 112 and s["project_id"] == "MOE-1" and s["tails"] == "" and "method_label" not in s
