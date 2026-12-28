"""refstop_diag：「參考資料」小標題提早結束搜尋的診斷旗標。

案例都是虛構短句（repo 為公開）。報告骨架沿用 test_method_screen.report()。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "analysis"), str(ROOT / "tests")]
import refstop_diag as rd  # noqa: E402
from test_method_screen import FILL, report  # noqa: E402

LESSON_REF = "參考資料\n某某(2015)。課程設計手冊。\n"
STATS = "前後測相關 r = .45，p < .01。\n"


def test_ziliao_inside_results_with_stats_before_real_refs_is_at_risk():
    d = rd.refstop_diag(report(result="附件教案一\n" + LESSON_REF + FILL + STATS))
    assert d["refstop_is_ziliao"] and d["refstop_later_ref"]
    assert d["refstop_later_stats"] >= 1
    assert d["refstop_at_risk"]


def test_ziliao_without_later_stats_is_not_at_risk():
    d = rd.refstop_diag(report(result="附件教案一\n" + LESSON_REF + FILL))
    assert d["refstop_is_ziliao"] and d["refstop_later_ref"]
    assert d["refstop_later_stats"] == 0
    assert not d["refstop_at_risk"]


def test_ziliao_as_the_only_reference_heading_is_not_at_risk():
    d = rd.refstop_diag(report(result=STATS, ref_head="參考資料\n", tail=STATS))
    assert d["refstop_is_ziliao"]
    assert not d["refstop_later_ref"]
    assert not d["refstop_at_risk"]


def test_normal_reference_heading_is_not_at_risk():
    d = rd.refstop_diag(report(result=STATS, tail="附錄\n" + STATS))
    assert d["refstop_heading"] and "參考文獻" in d["refstop_heading"]
    assert not d["refstop_is_ziliao"]
    assert not d["refstop_at_risk"]


def test_no_reference_heading():
    d = rd.refstop_diag(report(ref_head="", tail=""))
    assert d["refstop_heading"] is None
    assert not d["refstop_at_risk"]


def test_stop_heading_matches_frozen_analysis_region():
    """診斷停在哪裡，必須與 method_screen 0.1.1 的 analysis_region 一致。"""
    import method_screen as ms
    text = ms.nfkc(report(result="附件教案一\n" + LESSON_REF + FILL + STATS))
    body = ms.body_text(text)
    region, _ = ms.analysis_region(body, ms.locate_method(body))
    assert "r = .45" not in region  # 0.1.1 確實在「參考資料」停下（已知漏判機制）
    assert rd.refstop_diag(text)["refstop_is_ziliao"]


def test_fields_and_version_always_present():
    d = rd.refstop_diag("")
    assert set(d) == set(rd.FIELDS)
    assert d["refstop_diag_version"] == rd.DIAG_VERSION


def test_several_lesson_plans_each_with_ziliao():
    """多份教案各有「參考資料」，統計結果在第二份之後：範圍要延伸到真正的參考文獻標題。"""
    d = rd.refstop_diag(report(result="教案一\n" + LESSON_REF + FILL + "教案二\n" + LESSON_REF + FILL + STATS))
    assert d["refstop_is_ziliao"] and d["refstop_later_ref"]
    assert d["refstop_later_stats"] >= 1
    assert d["refstop_at_risk"]


def test_only_ziliao_headings_search_up_to_the_last_one():
    d = rd.refstop_diag(report(result="教案一\n" + LESSON_REF + STATS + "教案二\n", ref_head="參考資料\n", tail=STATS))
    assert d["refstop_later_stats"] == 1  # tail 在最後一個標題之後，不算
    assert d["refstop_at_risk"]
