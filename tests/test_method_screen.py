"""method_screen 的擷取與分類規則測試。

案例都是改寫過的短句，不含真實姓名或報告原文（repo 為公開）。
每組同時放「該命中」與「不該命中」的案例。
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
import method_screen as ms  # noqa: E402

FILL = "本課程每週進行小組討論並撰寫學習紀錄,教師依課綱安排單元活動。\n"


def report(method="以問卷了解學生看法。\n", result="學生回饋良好。\n", cover="", lit="",
           method_head="4. 研究設計與方法(Research Methodology)\n",
           result_head="5. 教學暨研究成果(Teaching and Research Outcomes)\n",
           ref_head="二. 參考文獻(References)\n", tail=""):
    cover = cover or "教育部教學實踐研究計畫成果報告\n" + "封面說明文字\n" * 60
    return (cover + "1. 研究動機與目的(Research Motive and Purpose)\n" + FILL * 3
            + "2. 文獻探討(Literature Review)\n" + lit + FILL * 3
            + method_head + FILL * 4 + method + result_head + result + FILL * 3 + ref_head + tail)


def run(**kw):
    rep = ms.extract_report(report(**kw))
    return rep, ms.classify("", rep, ms.load_cues())


# ------------------------------------------------------------------ 統計量字串
@pytest.mark.parametrize("s", [
    "達顯著水準p<.05", "結果為t(35)=2.31", "p值<.05", "t值為2.3", "t = \u22122.31", "F(1, 39) = 4.136",
    "p = .049", "(p=0.006)", "p > .05",
])
def test_stat_re_hits(s):
    assert ms.STAT_RE.search(ms.nfkc(s))


@pytest.mark.parametrize("s", [
    "https://example.org/v?x=1&t =2s", "step=3", "表 F (說明)", "Chart(3)", "help = 5", "map<3",
])
def test_stat_re_misses(s):
    assert not ms.STAT_RE.search(ms.nfkc(s))


# ------------------------------------------------------------------ A 成果段落的檢定
@pytest.mark.parametrize("result", [
    "以成對樣本t檢定分析前後測。\n",
    "單因子重複量數變異數分析顯示,重視程度在學期間並無改變。\n",
    "此份問卷的顯著性為 0.003,小於 0.005。\n",
    "兩班得分都有增加(p <.05)。\n",
    "以成對樣\n本 t 檢\n定分析前後測。\n",  # PDF 折行
])
def test_test_named_only_in_results_is_inferential(result):
    rep, c = run(result=result)
    assert rep["method_found"]
    assert c["method_label"] == "inferential"
    assert "body_strict" in c["inferential_basis"].split(";")


def test_weak_wording_is_kept_but_flagged():
    _, c = run(result="與去年學期成績相比,統計後無顯著\n差異。\n")
    assert c["method_label"] == "inferential"
    assert c["inferential_basis"] == "body_weak"


@pytest.mark.parametrize("result", ["學生的表達能力顯著提升。\n", "學習動機有顯著進步。\n", "學生回饋良好。\n"])
def test_colloquial_significant_is_not_inferential(result):
    _, c = run(result=result)
    assert c["method_label"] == "descriptive"
    assert c["inferential_basis"] == ""


def test_tests_cited_in_literature_review_do_not_count():
    _, c = run(lit="某研究以獨立樣本t檢定發現兩組有顯著差異。\n")
    assert c["method_label"] == "descriptive"


def test_tests_in_references_do_not_count():
    _, c = run(tail="某某(2010)。共變數分析與變異數分析的應用。\n")
    assert c["method_label"] == "descriptive"


def test_text_beyond_stored_method_limit_is_still_searched():
    rep, c = run(method=FILL * 250 + "最後以獨立樣本t檢定比較兩班。\n")
    assert len(rep["method_text"]) == 6000 < rep["method_chars"]
    assert "獨立樣本" not in rep["method_text"]
    assert c["method_label"] == "inferential"


def test_early_reference_line_does_not_end_search():
    _, c = run(lit="參考文獻\n", result="以成對樣本t檢定分析。\n")
    assert c["method_label"] == "inferential"


def test_method_missing_falls_back_to_results_section():
    rep, c = run(method_head="", method="", lit="某研究以獨立樣本t檢定比較兩組。\n", result="以卡方檢定分析。\n")
    assert not rep["method_found"]
    assert any("卡方" in s for s in rep["stat_snippets"])
    assert not any("獨立樣本" in s for s in rep["stat_snippets"])
    assert "body_strict" in c["inferential_basis"]


def test_snippet_cap_keeps_strong_evidence():
    noise = "".join(f"第{i}次課後學生覺得進步顯著,教師於是{'調整內容' * 25}。\n" for i in range(120))
    rep, c = run(result=noise + "最後以卡方檢定分析。\n")
    assert rep["snippets_truncated"] is True
    assert len(rep["stat_snippets"]) == ms.MAX_SNIPPETS
    assert any("卡方檢定" in s for s in rep["stat_snippets"])
    assert c["method_label"] == "inferential"


def test_reclassify_accepts_records_without_snippets():
    old = {"method_text": "以問卷調查。", "n_stat_strings": 0}
    assert ms.classify("", old, ms.load_cues())["method_label"] == "descriptive"
    old["method_text"] = "以成對樣本 t 檢定分析問卷。"
    assert ms.classify("", old, ms.load_cues())["inferential_basis"] == "method"


# ------------------------------------------------------------------ B 誤判
@pytest.mark.parametrize("m", [
    "教師藉由多層次問題引導學生。", "文字雲展示相對顯著性。", "選擇回歸傳統學習方式。",
    "相關分析結果如下。", "students showed significant improvement",
])
def test_method_wording_not_inferential(m):
    _, c = run(method="以問卷了解學生看法。" + m + "\n")
    assert (c["method_label"], c["inferential_basis"]) == ("descriptive", "")


@pytest.mark.parametrize("m", [
    "以多層次模型分析。", "以多層次線性模式分析。", "進行顯著性檢定。", "以線性迴歸預測成績。", "採迴歸分析。",
    "以多元回歸檢驗。", "以皮爾森積差相關檢驗。", "a statistically significant difference", "採單因子ANOVA。",
])
def test_method_wording_inferential(m):
    _, c = run(method=m + "\n")
    assert c["method_label"] == "inferential"
    assert "method" in c["inferential_basis"].split(";")


# ------------------------------------------------------------------ C 段落截斷
LONG = "本研究蒐集課堂觀察與學生訪談資料並整理為逐字稿以利後續分析再根據"


@pytest.mark.parametrize("wrapped", [
    LONG + "\n研究結果進行滾動修正。\n",
    LONG + "\n研究結果\n能夠深化課程設計。\n",
    LONG + "\n參考文獻的中英文資料。\n",
    LONG + "\n14\n研究結果\n能夠深化課程設計。\n",  # 折行跨頁，中間夾頁碼
    LONG + "逐字檢核研究成果並刪除不適切文句。\n",
    LONG + "\n5.教學暨研究成果 (p.9)及附件二。\n",
])
def test_inline_mentions_do_not_end_method(wrapped):
    rep, _ = run(method=wrapped + "本段之後仍屬方法。\n")
    assert "本段之後仍屬方法" in rep["method_text"]
    assert rep["end_rule"] == "numbered"
    assert "學生回饋良好" not in rep["method_text"]


@pytest.mark.parametrize("head,rule", [
    ("5. 教學暨研究成果(Teaching and Research Outcomes)\n", "numbered"),
    ("(六)、教學暨研究成果\n", "numbered"),
    ("肆、教學暨研究成果 教學暨研究成果(Teaching)\n", "numbered"),
    ("五. 研究成果與分析\n", "numbered"),
    ("5.教學暨研究成果 Teaching and Research Outcomes\n", "numbered"),
    ("4.5 研究成果\n", "numbered"),
    ("五、教學成效暨研究成果\n", "numbered"),
    ("教學暨研究成果\n", "unnumbered"),
    ("研究結果與討論\n", "unnumbered"),
    ("14\n教學暨研究成果\n", "unnumbered"),  # 標題前有頁碼
])
def test_real_headings_end_method(head, rule):
    rep, _ = run(method="本段是方法最後一句。\n", result_head=head)
    tail = "本段是方法最後一句。" + ("14" if head.startswith("14") else "")
    assert rep["method_text"].replace("\n", "").endswith(tail)
    assert rep["end_rule"] == rule


def test_end_not_found_is_reported():
    rep, _ = run(result_head="", ref_head="")
    assert rep["method_found"] and rep["end_rule"] == "not_found"


def test_plain_toc_is_not_taken_as_method():
    toc = ("教育部教學實踐研究計畫成果報告\n" + "說明\n" * 160 + "1. 研究動機與目的 1\n2. 文獻探討 3\n"
           "4. 研究設計與方法 5\n5. 教學暨研究成果 15\n")
    rep, _ = run(cover=toc, method="真正的方法內容。\n")
    assert "真正的方法內容" in rep["method_text"]
    assert "文獻探討" not in rep["method_text"]


def test_dashed_toc_is_not_taken_as_method():
    toc = ("教育部教學實踐研究計畫成果報告\n" + "說明\n" * 160 + "1. 研究動機與目的--------------1\n"
           "3. 研究方法--------------------4\n4. 教學暨研究成果--------------6\n")
    rep, _ = run(cover=toc, method="真正的方法內容。\n")
    assert "真正的方法內容" in rep["method_text"]
    assert "研究動機" not in rep["method_text"]


# ------------------------------------------------------------------ D 封面
@pytest.mark.parametrize("line,code", [
    ("計畫編號/Project Number：PZZ107999", "PZZ107999"),
    ("計畫編號/Project Number：PZZ1089999", "PZZ1089999"),
    ("計畫編號/Project Number：107-99-ZZ-999-99", "107-99-ZZ-999-99"),
    ("計畫編號PZZ1089999", "PZZ1089999"),
    ("核定編號/Project Number：MOE-999-TPRZZ-9999-999Y9", "MOE-999-TPRZZ-9999-999Y9"),
    ("產品型號 PZZ107999", None),
])
def test_project_code(line, code):
    assert ms.parse_cover(ms.nfkc(line))["project_code"] == code


@pytest.mark.parametrize("raw,date,prec", [
    ("2020/09/20", "2020-09-20", "day"),
    ("2023 年 8 月 20 日", "2023-08-20", "day"),
    ("108 年 9 月 20 日", "2019-09-20", "day"),
    ("108.9.18", "2019-09-18", "day"),
    ("112/08/09", "2023-08-09", "day"),
    ("中華民國一一○年八月十日", "2021-08-10", "day"),
    ("一一二年十二月二十一日", "2023-12-21", "day"),
    ("2025/07", "2025-07", "month"),
    ("2026 年 月 日", None, None),
    ("", None, None),
    ("2020/19/40", None, None),
    ("中 華 民 國 111 年 8 月 9 日", "2022-08-09", "day"),
    ("\n執行期間 2023.08.01 - 2024.07.31", None, None),  # 空白欄不可抓到後面的日期
    ("一一二年十一二月三日", None, None),
    ("一一二年十十月三日", None, None),
])
def test_submit_date(raw, date, prec):
    c = ms.parse_cover(ms.nfkc(f"繳交報告日期(Report Submission Date)：{raw}\n1\n"))
    assert (c["submit_date"], c["submit_date_precision"]) == (date, prec)


@pytest.mark.parametrize("line,name,has", [
    ("共同主持人(Co-Principal Investigator)：某甲", "某甲", True),
    ("協同主持人(Co-Principal Investigator)：某甲", "某甲", True),
    ("協同主持人(Co-Principal Investigator)：無 (N.A.)", "無 (N.A.)", False),
    ("共同主持人(Co-Principal Investigator)：N/A", "N/A", False),
    ("共同主持人(Co-Principal Investigator)：", "", False),
    ("計畫主持人(Principal Investigator)：某甲", None, None),
])
def test_co_pi(line, name, has):
    c = ms.parse_cover(ms.nfkc(line + "\n執行機構及系所(Institution)：某大學\n"))
    assert (c["co_pi"], c["has_co_pi"]) == (name, has)


def test_publish_field_absent_is_distinguished_from_failure():
    assert ms.parse_cover("計畫編號:PZZ107999\n")["publish_field_present"] is False
    c = ms.parse_cover("成果報告公開日期:■立即公開 □延後公開\n")
    assert (c["publish_field_present"], c["publish_choice"]) == (True, "immediate")


def test_stale_versions_detected():
    rows = [{"extract_version": ms.EXTRACT_VERSION}, {"id": "舊"}, {"extract_version": "0.0.9"}, {"error": "x"}]
    assert ms.stale_versions(rows) == {None, "0.0.9"}
    assert ms.stale_versions(rows[:1]) == set()


def test_version_recorded():
    assert run()[0]["extract_version"] == ms.EXTRACT_VERSION


# ------------------------------------------------------------------ 第二輪審查補充
def test_stat_strings_outside_analysis_region_do_not_count():
    two = "結果達顯著(p<.05)且(p<.01)。\n"
    for kw in ({"lit": two}, {"tail": two}):
        rep, c = run(**kw)
        assert (rep["n_stat_strings"], c["method_label"]) == (0, "descriptive")
    assert run(result=two)[0]["n_stat_strings"] == 2


@pytest.mark.parametrize("where", ["method", "result"])
@pytest.mark.parametrize("m", ["課程逐步回歸實體授課。", "鼓勵多元回歸生活經驗。", "參考Cohen等人(2018)的教材。", "學習動機達到顯著的進步。"])
def test_non_statistical_wording(where, m):
    base = "以問卷了解學生看法。"
    _, c = run(**{"method": base + "\n", where: base + m + "\n"})
    assert (c["method_label"], c["inferential_basis"]) == ("descriptive", "")


@pytest.mark.parametrize("m", [
    "以皮爾森積差相關檢視。", "Pearson 相關係數為 .4。", "採Mann–Whitney檢視。", "以McNemar檢視。", "chi-square was used.",
    "paired samples were compared.", "以PLS-SEM檢視。", "t 值 3.2 **", "Cohen's d 為大。", "效果量為 0.5。", "以逐步迴歸檢視。",
])
def test_test_names_in_results_are_strict(m):
    _, c = run(result=m + "\n")
    assert "body_strict" in c["inferential_basis"].split(";")


@pytest.mark.parametrize("m", ["兩者呈顯著正相關。", "有顯著的正向相關。", "實驗班顯著高於另一班。", "兩班差異不顯著。", "差異並未顯著。"])
def test_unspecified_comparisons_are_weak(m):
    _, c = run(result=m + "\n")
    assert c["inferential_basis"] == "body_weak"


def test_toc_with_missing_method_still_searches_results():
    toc = ("教育部教學實踐研究計畫成果報告\n" + "說明\n" * 160 + "1. 研究動機與目的 1\n2. 文獻探討 3\n"
           "5. 教學暨研究成果 15\n參考文獻 20\n")
    rep, c = run(cover=toc, method_head="", method="", result="以卡方檢定分析。\n")
    assert not rep["method_found"]
    assert c["method_label"] == "inferential"
    # 起點必須是真正的成果標題，不是目錄那一行；否則會把文獻探討算進來
    rep, _ = run(cover=toc, method_head="", method="", lit="某研究以獨立樣本t檢定比較兩組。\n")
    assert rep["stat_snippets"] == []


def test_running_header_before_unnumbered_heading():
    hdr = "教學實踐研究計畫成果報告格式與說明範例文件第一版\n"
    rep, _ = run(lit=hdr + FILL + hdr + FILL, method="本段是方法最後一句。\n" + hdr, result_head="教學暨研究成果\n")
    assert rep["end_rule"] == "unnumbered"
    assert rep["end_heading"] == "教學暨研究成果"


def test_snippet_edge_does_not_create_weak_hit():
    for pad in range(30, 46):
        _, c = run(result="以問卷檢定" + "學" * pad + "達到顯著提升。\n")
        assert "body_weak" not in c["inferential_basis"], pad


@pytest.mark.parametrize("kw,suspect", [
    ({}, False),
    ({"result_head": "", "ref_head": ""}, True),                    # 找不到結尾
    ({"result_head": ""}, True),                                    # 停在參考文獻
    ({"method": FILL * 300}, True),                                 # 過長
])
def test_method_suspect(kw, suspect):
    assert run(**kw)[0]["method_suspect"] is suspect


def test_figure_label_right_after_heading_is_not_the_end():
    rep, _ = run(method_head="4. 研究設計與方法(Research Methodology)\n研究架構\n研究設計\n資料分析\n研究結果\n研究工具\n",
                 method="本段是方法最後一句。\n", lit="這是常見的研究方法。\n" + FILL * 3)
    assert rep["method_text"].endswith("本段是方法最後一句。")
    assert rep["end_rule"] == "numbered"


# ------------------------------------------------------------------ 第三輪審查補充
@pytest.mark.parametrize("m", [
    "採魏克森符號等級檢視。", "採曼惠特尼檢視。", "以重複量數檢視。", "以路徑分析檢視。", "以皮爾遜相關檢視。", "雙因子變異數結果如下。",
    "Sig. = 0.03", "Sig.(2-tailed)", "結果為t(35) = 2.1。", "F(1, 39)=4.1", "p 值皆小於 0.05", "p 值均大於 .05",
])
def test_more_strict_wording(m):
    _, c = run(result=m + "\n")
    assert "body_strict" in c["inferential_basis"].split(";")


@pytest.mark.parametrize("m", ["前後測差異顯著。", "達 .05 顯著。", "有顯著正向影響。", "具顯著影響。", "可顯著預測成績。"])
def test_more_weak_wording(m):
    _, c = run(result=m + "\n")
    assert c["inferential_basis"] == "body_weak"


@pytest.mark.parametrize("m", ["修課學生 M = 20, F = 12。", "significant figures", "設計 designs 2 件。"])
def test_single_bare_numbers_are_not_tests(m):
    _, c = run(result=m + "\n")
    assert c["inferential_basis"] == ""


def test_reference_heading_with_page_number_still_ends_region():
    _, c = run(ref_head="參考文獻(References) 14\n", tail="某某(2010)。變異數分析的應用。\n")
    assert c["inferential_basis"] == ""


@pytest.mark.parametrize("kw", [{"method_head": "", "result_head": ""}, {"ref_head": ""}])
def test_unbounded_region_is_suspect(kw):
    assert run(**kw)[0]["method_suspect"] is True
