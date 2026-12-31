"""deidentify：去識別文字。人名、學校與內容全部虛構（repo 為公開）。"""
import csv
import json
import sys
from argparse import Namespace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analysis"))
import deidentify as d  # noqa: E402

REC = {"id": "g1", "teacherName": "甄虛構", "schoolName": "國立虛擬科技大學", "deptName": "假想管理系(所)"}
SCHOOLS = d.school_variants("國立虛擬科技大學") | d.school_variants("想像學校財團法人想像大學")
COVER = """教育部教學實踐研究計畫成果報告
計畫編號/Project Number：PBM1080001
執行期間：2019/08/01 – 2020/07/31
以遊戲提升學習動機之研究
計畫主持人(Principal Investigator)：甄虛構 Chen, Hsu-Kou
協同主持人(Co-Principal Investigator)：賈設人
執行機構及系所：國立虛擬科技大學 假想管理系
繳交報告日期：2020年9月18日"""
FILL = "本課程以小組討論與實作為主，學生每週完成一項任務並記錄學習歷程。\n" * 60
BODY = ("一、研究動機與目的\n" + FILL + "二、研究問題\n遊戲是否提升學習動機？\n三、研究方法\n前後測各 58 人。\n"
        "四、研究成果\n後測高於前測，t(58) = 2.31, p = .024, d = 0.61；R² = .35，χ²(2, N = 108) = 6.02。\n")
REFS = "參考文獻\n甄虛構（2018）。前導研究。虛構學報，1(2)，1-20。\n某某（2015）。課程設計。\nDoe, J. (2016). Games. Journal, 3, 5-9.\n"
APP = "附件一、學習動機量表\n1. 我喜歡這門課。\n"


def run(*pages, rec=REC, ov=()):
    return d.deidentify([{"text": p, "images": 0} for p in pages], rec, SCHOOLS, list(ov))


def body(extra=""):
    return run(COVER, BODY + extra, REFS + APP)


def test_cover_and_references_removed_appendix_and_results_kept():
    r = body()
    assert "第 1 頁：已刪除" in r["text"]
    for gone in ("PBM1080001", "甄虛構", "賈設人", "虛擬科技", "前導研究", "Doe"):
        assert gone not in r["text"]
    for kept in ("[第 2 頁]", "遊戲是否提升學習動機", "t(58) = 2.31, p = .024, d = 0.61", "R² = .35", "χ²(2, N = 108)", "[第 3 頁]", "學習動機量表"):
        assert kept in r["text"]
    assert r["flags"] == [] and r["leaks"] == []


@pytest.mark.parametrize("s, gone, label", [
    ("由甄 虛\n構負責授課", "甄", "[人名]"),
    ("賈設人協助觀課", "賈設人", "[人名]"),
    ("作者 Hsu-Kou Chen 先前", "Hsu", "[人名]"),
    ("先前研究（Chen, H.-K., 2018）", "Chen", "[人名]"),
    ("Chen Hsu-Kou 曾指出", "Hsu-Kou", "[人名]"),
    ("虛擬科技大學的學生", "虛擬", "[學校]"),
    ("在假想管理學系開課", "假想", "[系所]"),
    ("感謝想像大學支援", "想像大學", "[學校]"),
    ("國立另外大學附近", "另外", "[學校]"),
    ("at National Virtual University of Technology in", "Virtual", "[學校]"),
    ("寄到 abc.d@mail.example.edu.tw 洽詢", "example", "[電子郵件]"),
    ("見 https://example.edu.tw/a?b=1 說明", "example", "[網址]"),
    ("電話 02-2345-6789 分機 123。", "2345", "[電話]"),
    ("手機0912-345-678", "0912", "[電話]"),
    ("學號：B10812345 的", "B108", "[學號]"),
    ("編號 MOE-108-TPRBM-0001-001Y1 計畫", "TPRBM", "[計畫編號]"),
    ("經倫理審查通過（編號：NVU-108-001）", "NVU", "[審查編號]"),
    ("林小虛同學表示", "林小虛", "[人名]"),
    ("王志虛同學表示", "王志虛", "[人名]"),
    ("王○明表示", "王○", "[人名]"),
])
def test_identifiers(s, gone, label):
    t = body(s + "\n")["text"]
    assert gone not in t and label in t


@pytest.mark.parametrize("c", ["（Chen, 2018）", "Chen (2018) 指出", "Chen et al., 2018", "Chen, H. K. (2018)", "H.-K. Chen", "CHEN, H.-K."])
def test_pi_surname_in_citations_is_masked_without_english_name_on_cover(c):
    cover = COVER.replace(" Chen, Hsu-Kou", "")
    r = run(cover, BODY + "先前研究" + c + "。\n", REFS)
    assert "chen" not in r["text"].lower()


def test_bare_english_surname_is_shown_to_reviewer():
    r = body("由 Chen 設計\n")
    assert "Chen" in r["text"] and any(x == "可能是主持人的英文姓氏" for *_, x in r["suspects"])


# --- 2026-12-31 office 回報的漏遮與過度刪除，以虛構內容重現
Q = "親愛的同學您好：\n%s\n"


@pytest.mark.parametrize("s, gone", [
    ("研究者：甄虛構 敬上", "甄"), ("甄老師 敬上", "甄"), ("指導老師：甄虚構", "甄"), ("甄 教授", "甄"),
    ("研究者：王志明", "王志明"), ("作者：王明", "王明"), ("林小虛 敬上", "林小虛"),
    ("國立虛擬科技大學假想管理系", "假想"), ("國立虛擬科技大學 創新教學中心", "創新教學"), ("假管系辦公室", "假管"), ("假想系", "假想"),
])
def test_questionnaire_in_appendix(s, gone):
    for pages in ([COVER, BODY, REFS + APP + Q % s], [COVER, BODY + APP + Q % s]):  # 後者沒有參考文獻
        t = run(*pages)["text"]
        assert gone not in t and "親愛的同學" in t


@pytest.mark.parametrize("name", ["甄 虛構", "甄虛構 副教授", "甄虛構副教授", "甄虚構", "甄虛構(Chen Hsu Kou)"])
def test_record_name_formats(name):
    cover = COVER.replace("計畫主持人(Principal Investigator)：甄虛構 Chen, Hsu-Kou", "執行者")  # 只能靠清單
    assert "虛構" not in run(cover, BODY, REFS + APP + Q % "甄虛構 敬上", rec={**REC, "teacherName": name})["text"].replace("虛構學報", "")


def test_cover_name_on_next_line_or_with_title():
    for v in ("：\n甄虛構 副教授", "：甄虛構副教授", "：甄 虛 構"):
        cover = COVER.replace("：甄虛構 Chen, Hsu-Kou", v)
        r = run(cover, BODY, REFS + APP + Q % "甄虛構", rec={**REC, "teacherName": "別人名"})
        assert "甄" not in r["text"] and "封面姓名與清單不符" in r["flags"]


def test_name_check_does_not_rely_on_the_list_alone():
    r = run(COVER, BODY, REFS + APP + Q % "甄口構")  # 無法解碼的字
    assert "有疑似姓名的其他寫法" in r["flags"]
    assert "清單沒有可用的主持人姓名" in run(COVER, BODY, REFS, rec={**REC, "teacherName": "甄"})["flags"]


PROSE = "本研究參考過去文獻（某某，2015）設計課程，並依（某某，2016）修正教材，學生逐週完成任務。\n" * 80
UNNUMBERED = "前言\n" + PROSE + "研究成果\n後測高於前測。\n" + PROSE


@pytest.mark.parametrize("last", ["參考文獻 12", "參考文獻", "參考文獻\n12", "參考文獻 ........ 12"])
@pytest.mark.parametrize("main", [BODY, UNNUMBERED])
def test_toc_ending_with_references_does_not_delete_the_body(last, main):
    r = run(COVER, "目錄\n一、研究動機 ........ 1\n四、研究成果 ........ 8\n" + last, main, REFS)
    assert "後測高於前測" in r["text"] and "課程設計。" not in r["text"] and r["flags"] == []


@pytest.mark.parametrize("h", ["參考書目", "REFERENCES", "六 參考文獻", "【參考文獻】", "參考文獻與附件", "引用文獻", "伍、 參考文獻（APA）", "參 考 文 獻", "柒、參考文獻 References"])
def test_reference_heading_forms(h):
    r = run(COVER, BODY + "這是一行沒有句號而且長度超過二十個字的表格內容文字文字文字\n", REFS.replace("參考文獻", h) + APP)
    assert "課程設計。" not in r["text"] and "我喜歡這門課" in r["text"] and r["diag"]["ref_rule"] == "heading"


def test_references_without_heading_found_by_format():
    refs = "".join(f"某{c}（201{i}）。課程設計。虛構學報，{i}(1)，1-20。\n" for i, c in enumerate("甲乙丙丁戊己"))
    r = run(COVER, BODY, refs + APP)
    assert "虛構學報" not in r["text"] and "我喜歡這門課" in r["text"]
    assert "沒有可用的參考文獻標題，依書目格式刪除" in r["flags"]


def test_lesson_plan_reference_heading_does_not_hide_the_real_bibliography():
    refs = "".join(f"某{c}（201{i}）。課程設計。虛構學報，{i}(1)，1-20。\n" for i, c in enumerate("甲乙丙丁戊己"))
    lesson = "參考資料\n某某（2015）。教案。\n" + "學生依序上台報告並討論\n" * 12
    r = run(COVER, BODY + lesson, refs + APP)
    assert "虛構學報" not in r["text"] and "上台報告" in r["text"] and "我喜歡這門課" in r["text"]
    assert r["diag"]["ref_rule"] == "heading+cluster" and "標題以外另有連續書目，依書目格式刪除" in r["flags"]


def test_scattered_entries_left_are_flagged():
    scattered = "".join(f"某某（201{i}）。課程設計。\n" + "學生依序上台報告並討論\n" * 8 for i in range(6))
    r = run(COVER, BODY, REFS + scattered)
    assert "可能還有書目沒刪" in r["flags"] and r["diag"]["ref_entries_left"] >= 5


def test_content_after_references_without_heading_is_kept():
    r = run(COVER, BODY, REFS + "親愛的同學您好。\n" + "請依實際感受作答，沒有標準答案。\n" * 12)
    assert r["text"].count("沒有標準答案") >= 11


def test_excessive_reference_share_is_not_deleted():
    refs = "參考文獻\n" + "".join(f"某某（2015）。課程設計第{i}冊。虛構學報，{i}(1)，1-20。\n" for i in range(300))
    r = run(COVER, BODY, refs)
    assert "刪除比例過高，參考文獻未刪除" in r["flags"] and "課程設計第9冊" in r["text"]


def test_too_much_deleted_and_too_little_text_are_different_flags():
    assert run(COVER, BODY, REFS, ov=[("drop_page", "2")])["flags"][-1] == "刪除過多"


@pytest.mark.parametrize("s", [
    "全臺灣大學生的調查", "平台大量使用", "許多同學認為", "任課老師說明", "成績達到顯著", "高年級老師",
    "p < .001，F(2, 105) = 4.56", "平均 3.45（SD = 0.82）", "2018-2019 學年", "相關係數 0.912345", "關係與體系", "資訊系統的使用", "教育所需的資源", "提高老師參與", "作者：高中生", "張貼作品", "教育系列講座",
])
def test_ordinary_text_untouched(s):
    rec = {**REC, "teacherName": "高虛構", "schoolName": "國立臺灣大學", "deptName": "資訊教育系"}
    r = d.deidentify([{"text": COVER, "images": 0}, {"text": BODY + s + "\n", "images": 0}, {"text": REFS, "images": 0}], rec,
                     d.school_variants("國立臺灣大學"))
    assert s in r["text"]


def test_own_abbreviation_and_defined_short_name():
    rec = {**REC, "schoolName": "國立臺灣大學"}
    r = run(COVER, BODY + "台大學生與台大的課程。國立虛擬科技大學（以下簡稱虛科）位於北部，虛科學生多。\n", REFS, rec=rec)
    assert "台大的" not in r["text"] and "虛科" not in r["text"]


def test_reference_heading_with_statistics_is_not_deleted():
    r = run(COVER, BODY + "參考資料\n某某（2015）。教案。\n前測 t(30) = 2.10, p = .04。\n", REFS)
    assert "t(30) = 2.10" in r["text"]
    assert "參考文獻段落含統計結果，未刪除" in r["flags"]


def test_cover_sharing_page_with_abstract_keeps_abstract():
    r = run(COVER + "\n摘要\n本研究探討遊戲。\n" + BODY, REFS)
    assert "本研究探討遊戲" in r["text"] and "PBM1080001" not in r["text"]
    assert "封面與內文同頁" in r["flags"]


def test_image_pages_are_marked_for_the_model():
    pages = [{"text": COVER, "images": 1}, {"text": BODY, "images": 2}, {"text": "", "images": 1}, {"text": REFS, "images": 0}]
    r = d.deidentify(pages, REC, SCHOOLS)
    assert r["image_pages"] == [2, 3]
    assert "[第 2 頁；有圖片，未附上]" in r["text"] and "[第 3 頁：沒有文字；有圖片，未附上]" in r["text"]


def test_body_page_mentioning_cover_words_is_kept():
    r = run(COVER, "前言\n本課程的執行期間為一學期，計畫主持人負責授課，執行機構提供場地。\n" + BODY, REFS)
    assert "提供場地" in r["text"] and r["flags"] == []


def test_no_cover_is_flagged():
    assert "找不到封面" in run(BODY, REFS)["flags"]


def test_scanned_pdf_is_flagged():
    assert any("文字過少" in f for f in run("", "", "")["flags"])


def test_overrides():
    r = run(COVER, BODY + "雲朵社區\n第二行\n", REFS + APP, ov=[("mask", "雲朵社區"), ("drop_lines", "3:6-6")])
    assert "雲朵" not in r["text"] and "[人工遮蔽]" in r["text"] and "我喜歡" not in r["text"] and "學習動機量表" in r["text"]
    r = run(COVER, BODY, REFS + APP, ov=[("drop_page", "3")])
    assert "我喜歡" not in r["text"]
    r = run(COVER, BODY, REFS + APP, ov=[("restore_lines", "3:3")])
    assert "課程設計" in r["text"]


def test_leak_check_is_independent_of_masking():
    terms = [("人名", "甄虛構", None)]
    assert d.leaks("甄．虛 構".replace("．", "."), terms, []) == ["甄虛構"]
    assert d.leaks("甄虛構", terms, ["甄虛構"]) == []


@pytest.fixture
def workdir(tmp_path, monkeypatch):
    (tmp_path / "pdf").mkdir()
    (tmp_path / "records.jsonl").write_text(json.dumps(REC, ensure_ascii=False) + "\n", encoding="utf-8")
    (tmp_path / "key.csv").write_text("no,id\n1,g1\n", encoding="utf-8-sig")
    pages = [COVER, BODY, REFS + APP]
    monkeypatch.setattr(d, "read_pdf", lambda p: [{"text": x, "images": 0} for x in pages])
    out = tmp_path / "out"
    a = Namespace(pdf_dir=tmp_path / "pdf", key=tmp_path / "key.csv", records=tmp_path / "records.jsonl", only=None, out_dir=out)
    return a, out, pages


def edit_review(out, **kw):
    rows = d.read_csv(out / "local/review.csv")
    d.save_csv(out / "local/review.csv", [{**r, **kw} for r in rows], d.REVIEW)


def test_release_requires_human_pass_and_unchanged_text(workdir):
    a, out, pages = workdir
    d.cmd_run(a)
    d.cmd_release(a)
    assert not list((out / "release").glob("R*.txt"))
    edit_review(out, decision="通過")  # 沒有填檢查人
    d.cmd_release(a)
    assert not list((out / "release").glob("R*.txt"))
    for leak in ("", "1"):  # 人工判斷沒填或有外洩
        edit_review(out, decision="通過", checked_by="甲", pi_leak_1_0=leak)
        d.cmd_release(a)
        assert not list((out / "release").glob("R*.txt"))
    edit_review(out, decision="通過", checked_by="甲", pi_leak_1_0="0")
    d.cmd_run(a)  # 內容相同，保留檢查結果
    d.cmd_release(a)
    f = list((out / "release").glob("R*.txt"))
    assert len(f) == 1 and "甄虛構" not in f[0].read_text(encoding="utf-8")
    manifest = (out / "release/manifest.csv").read_text(encoding="utf-8-sig")
    assert "g1" not in manifest
    pages[1] += "新增一行。\n"  # 內容改變：檢查結果作廢，已放行的檔案撤回
    d.cmd_run(a)
    d.cmd_release(a)
    assert not list((out / "release").glob("R*.txt"))


def test_human_fields_survive_rerun_and_old_note_is_migrated(workdir):
    a, out, pages = workdir
    d.cmd_run(a)
    edit_review(out, note="外洩=1；附錄有姓名", pi_leak_1_0="")
    pages[1] += "新增一行。\n"
    d.cmd_run(a)
    r = d.read_csv(out / "local/review.csv")[0]
    assert (r["pi_leak_1_0"], r["note"]) == ("1", "附錄有姓名")
    d.cmd_run(a)
    assert d.read_csv(out / "local/review.csv")[0]["pi_leak_1_0"] == "1"


def test_diag_has_no_names_or_text(workdir):
    a, out, _ = workdir
    d.cmd_run(a)
    t = (out / "diag.csv").read_text(encoding="utf-8-sig")
    assert "虛" not in t and "g1" not in t and d.read_csv(out / "local/map.csv")[0]["code"] not in t


def test_failed_report_leaves_no_text(workdir, monkeypatch):
    a, out, _ = workdir
    d.cmd_run(a)
    monkeypatch.setattr(d, "read_pdf", lambda p: 1 / 0)
    d.cmd_run(a)
    assert not list((out / "local/text").iterdir())
    assert "處理失敗" in d.read_csv(out / "local/review.csv")[0]["flags"]


def test_code_does_not_reveal_id_and_is_stable(workdir):
    a, out, _ = workdir
    d.cmd_run(a)
    first = d.read_csv(out / "local/map.csv")
    d.cmd_run(a)
    assert d.read_csv(out / "local/map.csv") == first


def test_output_inside_tracked_folder_is_refused():
    with pytest.raises(SystemExit):
        d.check_out_dir(ROOT / "docs" / "deid")
    d.check_out_dir(ROOT / "data" / "deid_pilot")


def test_untracked_folder_in_another_clone_is_refused(tmp_path):
    import subprocess
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    with pytest.raises(SystemExit):
        d.check_out_dir(tmp_path / "data" / "deid_pilot")
