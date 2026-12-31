import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
import symbol_extract as se  # noqa: E402
from method_screen import nfkc  # noqa: E402

TEXT = nfkc(
    "實驗組後測平均數（M = 78.40, SD = 9.20）高於對照組，t(60) = 2.52, p = .014, Cohen's d = 0.64。"
    "共變數分析顯示組別效果達顯著，F(1, 59) = 5.87，p＝.018，ηp² = .09。"
    "兩組學習動機未達顯著差異（t=1.21，p＞.05）。"
    "成對樣本t檢定達顯著（t(31)=4.35，p<.001），自我效能呈現邊緣顯著（p=.06）。"
    "期中考成績之差異p值為0.03。兩組差異達顯著水準（P<0.05），t值為2.31。"
    "相關係數r=.45，p=.000。χ²(2) = 7.31，p = .026。\n*p < .05")


def kinds(items):
    return [i["kind"] for i in items]


def test_p_values_fullwidth_and_verbal():
    ps = [i for i in se.find_items(TEXT) if i["kind"] == "p"]
    assert [(i["comp"], i["value"]) for i in ps if not i["note"]] == [
        ("=", .014), ("=", .018), (">", .05), ("<", .001), ("=", .06), ("=", .03), ("<", .05), ("=", 0.0), ("=", .026)]
    assert sum(i["verbal"] for i in ps) == 1
    assert sum(i["note"] for i in ps) == 1  # 表格附註不算


def test_tests_and_df():
    items = se.find_items(TEXT)
    t = [i for i in items if i["kind"] == "t"]
    assert [(i["df"], i["value"]) for i in t] == [("(60)", 2.52), (None, 1.21), ("(31)", 4.35)]  # 「t值為2.31」沒有等號，不擷取
    f = [i for i in items if i["kind"] == "F"]
    assert f[0]["df"] == "(1, 59)" and f[0]["value"] == 5.87
    assert kinds(items).count("chi2") == 1 and kinds(items).count("r") == 1


def test_sd_is_not_effect_size():
    items = se.find_items(nfkc("M = 3.2, SD = 0.8, SE = 0.1；d = 0.5；Hedges' g = 0.31；R² = .12；效果量為 0.42"))
    assert kinds(items) == ["es:d", "es:g", "es:R2", "es:effect_zh"]


def test_summary_pairs_effect_size_within_sentence():
    s = se.summarise(TEXT, se.find_items(TEXT))
    assert (s["n_tF"], s["n_tF_df"], s["n_tF_es"]) == (4, 3, 2)
    assert (s["n_p"], s["n_p_exact"], s["n_p_zero"], s["n_p_nonsig"], s["n_p_note"]) == (9, 5, 1, 2, 1)
    assert s["es_kinds"] == "d|eta2"


def test_no_match_inside_words_or_plain_chinese():
    assert se.find_items(nfkc("本研究採 pre-test 與 post-test，step = 3，結果達顯著水準，group = 2。")) == []


def row(file, **n):
    base = {k: 0 for k in se.FIELDS if k.startswith("n_")}
    return {"file": file, "id": file.split("_")[1][:-4], "year": file[:3], "error": "", **base, **n}


def test_draw_audit_excludes_and_is_reproducible():
    rows = [row(f"110_{k}.pdf", n_p=k % 3) for k in range(60)]
    a = se.draw_audit(rows, {"1", "2"}, 10, 5)
    assert a == se.draw_audit(rows, {"1", "2"}, 10, 5)
    assert len(a) == 15 and not {r["id"] for r in a} & {"1", "2"}
    assert sum(r["stratum"] == "zero" for r in a) == 5 and [r["no"] for r in a] == list(range(1, 16))


def test_summary_table_has_only_aggregates():
    lines = se.summary_table([row("110_a.pdf", n_p=2, n_p_exact=1, n_tF=2, n_tF_es=1, n_tF_df=2), row("111_b.pdf")])
    assert lines[2].startswith("| 110 | 1 | 100.0% | 100.0% | 2 | 100.0% | 50.0% | 2 | 50.0% |")
    assert ".pdf" not in "\n".join(lines)


def test_score():
    items = [{"kind": "p", "correct_1_0": "1"}, {"kind": "es:d", "correct_1_0": "0"}, {"kind": "t", "correct_1_0": ""}]
    reps = [{"missed_0_1_2": "0", "image_table_1_0": "1"}, {"missed_0_1_2": "", "image_table_1_0": ""}]
    out = se.score(items, reps)
    assert "已核對 2／3 筆，正確 50.0%" in out[0] and "已判讀 1／2 份" in out[-1]


def test_mark_text_escapes_and_labels():
    region = nfkc("成績<b>差異，t(60) = 2.52, p = .014, d = 0.64。*p < .05")
    items = se.find_items(region)
    for i in items:
        i["context"] = region[max(0, i["start"] - se.PAD): i["end"] + se.PAD].replace("\n", " ")
    t = next(i for i in items if i["kind"] == "t")
    lost = se.assign_rows(items, [{"text": t["text"], "context": t["context"], "row": 7},
                                  {"text": "不存在", "context": "x", "row": 8}])
    out = se.mark_text(region, items)
    assert lost == 1 and "&lt;b&gt;" in out and "<b>" not in out
    assert '<span class="df">(60)</span>' in out and '<sup class="n">7</sup>' in out
    assert "抽查表第 7 列" in out and "未列入抽查表" in out and 'class="note"' in out
    assert out.count("<mark") == len(items)
    assert "範圍外" in se.mark_text(region, se.find_items(region), outside=True)


def test_region_parts_matches_region_of():
    text = ("封面" * 200 + "\n一、研究動機與目的\n" + "說明文字。" * 80 + "\n二、研究設計與方法\n" + "採準實驗設計。" * 30
            + "\n三、研究成果\nt(60) = 2.52, p = .014。" + "成果說明。" * 30 + "\n參考文獻\nSmith (2020). p = .03\n")
    before, region, after, bounded = se.region_parts(text)
    assert region == se.region_of(text)[0]
    if before or after:
        assert "p = .03" not in region
