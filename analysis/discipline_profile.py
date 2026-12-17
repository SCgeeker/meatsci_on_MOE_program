"""保留樣本 60 份的學門格式與內容特徵（描述用，不是編碼結果）。

用途：比較各學門報告在格式（範本、章節、圖片頁、附件）與內容（成果測量、設計、
統計報告）上的差異，作為選擇編碼系統的依據。關鍵詞只供描述，不寫回編碼本，
也不更動凍結的篩選規則 0.1.1。

    uv run python analysis/discipline_profile.py samples/holdout60 \
        --out data/holdout_discipline_features.csv --summary docs/discipline_profile_table.md

逐份特徵輸出到 data/holdout_*（.gitignore 已排除），只把分組彙總寫進 docs。
"""
from __future__ import annotations

import argparse
import csv
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

import pdfplumber

# 學門合併：網站 domainName 有 14 類，多數只有 1–3 份，比較時併為 8 群（暫定，可改）
GROUPS = {
    "通識(含體育)": "通識與體育",
    "通識(含體育)-通識課程": "通識與體育",
    "通識(含體育)-體育課程": "通識與體育",
    "工程": "工程",
    "人文藝術及設計": "人文藝術設計",
    "商業及管理": "商業管理",
    "數理": "數理",
    "醫護": "醫護與生技農民生",
    "生技農科": "醫護與生技農民生",
    "民生": "醫護與生技農民生",
    "教育": "教育與社會",
    "社會(含法政)": "教育與社會",
    "[專案]技術實作": "專案（技術實作、USR）",
    "[專案]大學社會責任(USR)": "專案（技術實作、USR）",
}

LOW_TEXT_CHARS = 120  # 每頁非空白字元少於此數視為圖片頁（照片、掃描、圖片表格）

HEAD = r"(?m)^\s*(?:[一二三四五六七八九十壹貳參肆伍陸柒]+\s*[、.．]|[(（][一二三四五六七八九十]+[)）]|\d+\s*[.．、])\s*"
SECTIONS = {
    "sec_question": HEAD + r"研究問題",
    "sec_teaching_plan": HEAD + r"教學(設計與規劃|規劃與設計)",
    "sec_method": HEAD + r"(研究設計與(執行)?方法|研究方法)",
    "sec_outcome": HEAD + r"教學暨研究成果",
    "sec_reflection": HEAD + r"建議與省思",
    "sec_refs": HEAD + r"參考文獻",
    "sec_appendix": HEAD + r"(附件|附錄)",
}

# 內容線索：只在「方法起點至全文參考文獻」範圍比對
CUES = {
    # 成果測量
    "m_test": r"前測|後測|測驗|考試|學業成績|學期成績|期中考|期末考",
    "m_scale": r"量表|問卷|李克特|Likert",
    "m_rubric": r"評分規準|評量規準|[Rr]ubric|評分表|評分標準|評量表|檢核表",
    "m_product": r"作品|成品|展演|展覽|成果展|競賽|專題|演出|海報|發表會|提案|原型|雛型",
    "m_cert": r"證照|檢定考|技能檢定|國家考試|執照",
    "m_physical": r"體適能|心肺|肌力|柔軟度|運動技能|動作技能",
    "m_analytics": r"學習歷程|學習平台|後台|點閱|觀看次數|Moodle|LMS|學習紀錄",
    "m_qual": r"訪談|焦點團體|觀察|反思|省思日誌|學習單|回饋單|開放式",
    # 設計
    "d_two_group": r"實驗組|控制組|對照組|實驗班|對照班|控制班|準實驗",
    "d_one_group": r"單組前後測|單一組|單組",
    "d_cohort": r"往年|歷屆|前一學期|不同學期|未融入|去年|上學期",
    # 統計與報告
    "s_ttest": r"t\s*-?\s*(檢定|考驗|test)|成對樣本|配對樣本|獨立樣本|相依樣本",
    "s_anova": r"變異數分析|ANOVA|共變數|ANCOVA|重複量數",
    "s_corr_reg": r"相關係數|皮爾[森遜]|Pearson|迴歸|回歸分析",
    "s_nonpar": r"無母數|Wilcoxon|Mann.?Whitney|魏克[森遜]|卡方|Kruskal",
    "s_p_value": r"(?<![A-Za-z])p\s*[<>=≦≤]\s*0?\.\d",
    "s_effect": r"效果量|effect size|Cohen'?s?\s*d|η\s*2|η²",
    "s_reliab": r"Cronbach|信度",
    "s_n_stated": r"\d+\s*(位|名|人)(學生|學員|受試|修課|同學)?",
    # 研究倫理
    "e_ethics": r"研究倫理|倫理審查|IRB|知情同意|同意書|人體研究",
}


def norm(s: str) -> str:
    return unicodedata.normalize("NFKC", s)


def extract(pdf_path: Path) -> tuple[list[str], list[int]]:
    texts, imgs = [], []
    with pdfplumber.open(pdf_path) as pdf:
        for pg in pdf.pages:
            texts.append(norm(pg.extract_text() or ""))
            imgs.append(len(pg.images))
    return texts, imgs


def last_match(pattern: str, text: str) -> int | None:
    ms = list(re.finditer(pattern, text))
    return ms[-1].start() if ms else None


TOC_LINE = re.compile(r"\.{4,}|…|·{3,}|p\.?\s*\d+\s*$")


def first_match(pattern: str, text: str) -> int | None:
    """第一個不是目錄行（點線或頁碼結尾）的標題位置。"""
    for m in re.finditer(pattern, text):
        end = text.find("\n", m.start())
        if not TOC_LINE.search(text[m.start() : end if end != -1 else len(text)]):
            return m.start()
    return None


def features(texts: list[str], imgs: list[int]) -> dict:
    full = "\n".join(texts)
    nonspace = [len(re.sub(r"\s", "", t)) for t in texts]
    cid = full.count("(cid:")
    f: dict = {
        "pages": len(texts),
        "chars": sum(nonspace),
        "unreadable": cid > 500,
        "img_only_pages": sum(c < LOW_TEXT_CHARS for c in nonspace),
        "pages_with_images": sum(i > 0 for i in imgs),
    }
    f["img_only_share"] = round(f["img_only_pages"] / max(f["pages"], 1), 3)
    head = full[: max(len(full) // 6, 3000)]
    f["has_abstract"] = bool(re.search(r"摘\s*要|Abstract", head))
    f["has_ai_statement"] = bool(re.search(r"AI\s*工具|生成式\s*AI.*聲明|倫理聲明", head))
    f["bilingual_headings"] = bool(re.search(r"Research Motive|Teaching and Research Outcomes", full))
    for k, pat in SECTIONS.items():
        f[k] = bool(re.search(pat, full))
    # 參考文獻類標題的數目（多於 1 表示附件或教案也有參考資料小節，0.1.1 的漏判成因）
    f["n_ref_headings"] = len(re.findall(r"(?m)^\s*\S{0,6}\s*(參考文獻|參考資料|References)\s*(\(References\))?\s*$", full))

    m_start = first_match(SECTIONS["sec_method"], full)
    r_end = last_match(SECTIONS["sec_refs"], full)
    a_start = last_match(SECTIONS["sec_appendix"], full)
    body = full[m_start or 0 : r_end if r_end and (m_start is None or r_end > m_start) else len(full)]
    f["method_located"] = m_start is not None
    f["appendix_share"] = round((len(full) - a_start) / len(full), 3) if a_start and len(full) else 0.0
    for k, pat in CUES.items():
        f[k] = len(re.findall(pat, body))
    f["any_inferential_cue"] = any(f[k] for k in ("s_ttest", "s_anova", "s_corr_reg", "s_nonpar", "s_p_value"))
    return f


def summarize(rows: list[dict]) -> str:
    groups = defaultdict(list)
    for r in rows:
        groups[r["group"]].append(r)
    order = sorted(groups, key=lambda g: -len(groups[g]))
    bool_cols = [
        ("has_abstract", "有摘要"), ("has_ai_statement", "有 AI 聲明"), ("sec_teaching_plan", "有教學設計章"),
        ("sec_appendix", "有附件章"), ("method_located", "找得到方法章"),
    ]
    present_cols = [(k, k) for k in CUES]
    lines = ["| 群 | n | 年度 | 頁數中位數 | 圖片頁比例中位數 | 附件篇幅中位數 | 參考文獻類標題 ≥2 |"
             + "".join(f" {lab} |" for _, lab in bool_cols)]
    lines.append("|" + "---|" * (7 + len(bool_cols)))

    def med(xs):
        xs = sorted(xs)
        return xs[len(xs) // 2] if len(xs) % 2 else (xs[len(xs) // 2 - 1] + xs[len(xs) // 2]) / 2

    for g in order + ["全部"]:
        rs = rows if g == "全部" else groups[g]
        yrs = sorted(int(r["year"]) for r in rs)
        cells = [g, str(len(rs)), f"{yrs[0]}–{yrs[-1]}", f"{med([r['pages'] for r in rs]):g}",
                 f"{med([r['img_only_share'] for r in rs]):.2f}", f"{med([r['appendix_share'] for r in rs]):.2f}",
                 f"{sum(r['n_ref_headings'] >= 2 for r in rs)}"]
        cells += [f"{sum(bool(r[k]) for r in rs)}" for k, _ in bool_cols]
        lines.append("| " + " | ".join(cells) + " |")
    lines += ["", "內容線索：方法起點至參考文獻範圍內**至少出現一次**的報告數（不可讀的檔案不計）", ""]
    lines.append("| 群 | n | " + " | ".join(k for k, _ in present_cols) + " |")
    lines.append("|" + "---|" * (2 + len(present_cols)))
    for g in order + ["全部"]:
        rs = [r for r in (rows if g == "全部" else groups[g]) if not r["unreadable"]]
        lines.append(f"| {g} | {len(rs)} | " + " | ".join(str(sum(r[k] > 0 for r in rs)) for k, _ in present_cols) + " |")
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sample_dir", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--summary", type=Path)
    a = ap.parse_args()
    with open(a.sample_dir / "manifest.csv", encoding="utf-8-sig") as fh:
        manifest = list(csv.DictReader(fh))
    rows = []
    for m in manifest:
        texts, imgs = extract(a.sample_dir / m["pdf"])
        r = {"no": m["no"], "year": m["project_year"], "domain": m["domain"],
             "group": GROUPS.get(m["domain"], m["domain"])}
        r.update(features(texts, imgs))
        rows.append(r)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    if a.summary:
        a.summary.write_text(summarize(rows), encoding="utf-8")
    print(f"{len(rows)} reports -> {a.out}")


if __name__ == "__main__":
    main()
