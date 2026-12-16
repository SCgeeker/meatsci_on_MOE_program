#!/usr/bin/env python3
"""
計畫 → 發表 連結

兩條互補路徑：
  selfreport  從成果報告全文抽「成果發表/發表情形」段落中的自陳發表（主要來源；
              教學實踐成果多發表於中文期刊與研討會，國際資料庫覆蓋不足）。
  openalex    以計畫名稱關鍵詞（＋主持人英文姓名，若有）查 OpenAlex，
              取計畫年度之後的候選文獻，附標題相似度，供人工確認。

輸出都是「候選」，需人工核對（同名同姓、題目改寫、會議論文轉期刊等）。
中文期刊的系統性查核建議另用華藝 Airiti、國圖臺灣期刊論文索引、
以及教育部《教學實踐與創新》期刊目錄（這些來源多無公開 API，需手動或另議）。

用法：
  python linkage/pub_lookup.py selfreport data/pdfs --out data/selfreported_pubs.csv
  python linkage/pub_lookup.py openalex data/projects.csv --out data/openalex_candidates.csv \
         --mailto you@example.org
    projects.csv 欄位：project_id, title, year[, pi_name_en]
"""
from __future__ import annotations

import argparse
import csv
import difflib
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))

SECTION_RE = re.compile(r"(研究成果發表|成果發表|發表情形|學術發表|論文發表|成果推廣|publications?)", re.I)
END_RE = re.compile(r"\n\s*(參考文獻|References|附錄|Appendix|[七八九十]、)", re.I)
# 一筆文獻：含括號年份（APA 中英文）或「民國年」，且有出處線索
ITEM_HINT_RE = re.compile(
    r"([（(]\s*(20[12]\d|1[01]\d)\s*[)）]|1[01]\d\s*年)"
    r".*(期刊|學報|研討會|教學實踐與創新|Journal|Conference|Proceedings|《|〈|\d+\s*[（(]\d+[)）]|pp?\.|\d+\s*[-–]\s*\d+)",
    re.I)


# --------------------------------------------------------------------------- self-report
def cmd_selfreport(a):
    from prescreen_reports import load_text, normalise
    files = []
    for x in map(Path, a.inputs):
        files += sorted(x.glob("*.pdf")) + sorted(x.glob("*.txt")) if x.is_dir() else [x]
    out_rows = []
    for f in files:
        try:
            text, _, scanned = load_text(f, 200)
        except Exception as e:
            out_rows.append({"file": f.name, "error": str(e)})
            continue
        text = normalise(text)
        found = 0
        for m in SECTION_RE.finditer(text):
            seg = text[m.end(): m.end() + a.window]
            e = END_RE.search(seg)
            seg = seg[: e.start()] if e else seg
            for line in re.split(r"\n(?=\s*(?:\d+[.、]|[（(]\d+[)）]|[-•●▪])?\s*\S)", seg):
                line = line.strip()
                if 15 < len(line) < 400 and ITEM_HINT_RE.search(line):
                    out_rows.append({"file": f.name, "item": line,
                                     "year": (re.search(r"20[12]\d", line) or [""])[0],
                                     "type": "conference" if re.search(r"研討會|Conference|Proceedings", line, re.I)
                                     else "journal"})
                    found += 1
        if not found:
            out_rows.append({"file": f.name, "item": "", "note": "scanned?" if scanned else "no section found"})
    # 同檔案重複段落去重
    seen, dedup = set(), []
    for r in out_rows:
        k = (r["file"], r.get("item"))
        if k not in seen:
            seen.add(k)
            dedup.append(r)
    write_csv(a.out, dedup)
    print(f"{len(files)} 份報告，{sum(1 for r in dedup if r.get('item'))} 筆自陳發表 → {a.out}")


# --------------------------------------------------------------------------- OpenAlex
def openalex_get(path: str, params: dict, mailto: str | None) -> dict:
    if mailto:
        params = {**params, "mailto": mailto}
    url = "https://api.openalex.org/" + path + "?" + urllib.parse.urlencode(params)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                return json.load(r)
        except Exception as e:
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)
    return {}


def keywords(title: str, k: int = 6) -> str:
    # 中文標題：去掉常見計畫套語，保留實質詞；OpenAlex 以全文檢索比對
    t = re.sub(r"(之|以|在|對|於|的|研究|探究|探討|計畫|教學實踐|應用|運用|提升|成效)", " ", title)
    toks = [x for x in re.split(r"[\s：:，,、\-—()（）「」]+", t) if len(x) >= 2]
    return " ".join(toks[:k])


def cmd_openalex(a):
    projects = list(csv.DictReader(open(a.projects, encoding="utf-8-sig")))
    out = []
    for i, p in enumerate(projects, 1):
        year = int(p.get("year") or 0)
        if year and year < 1911 + 200:  # 民國年 → 西元
            year += 1911
        params = {"search": keywords(p["title"]), "per-page": a.per_query,
                  "select": "id,doi,title,publication_year,authorships,primary_location,language"}
        if year:
            params["filter"] = f"publication_year:{year}-{year + a.lag_years}"
        try:
            res = openalex_get("works", params, a.mailto).get("results", [])
        except Exception as e:
            out.append({"project_id": p["project_id"], "error": str(e)})
            continue
        pi = (p.get("pi_name_en") or "").lower()
        for w in res:
            authors = [au["author"]["display_name"] for au in w.get("authorships", [])]
            src = ((w.get("primary_location") or {}).get("source") or {}).get("display_name")
            out.append({
                "project_id": p["project_id"],
                "project_title": p["title"],
                "work_title": w.get("title"),
                "doi": w.get("doi"),
                "year": w.get("publication_year"),
                "venue": src,
                "authors": "; ".join(authors[:8]),
                "title_sim": round(difflib.SequenceMatcher(None, p["title"], w.get("title") or "").ratio(), 3),
                "pi_name_match": bool(pi) and any(pi in x.lower() or x.lower() in pi for x in authors),
            })
        print(f"[{i}/{len(projects)}] {p['project_id']}: {len(res)} 候選", file=sys.stderr)
        time.sleep(a.delay)
    write_csv(a.out, out)


def write_csv(path, rows):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    keys = sorted({k for r in rows for k in r}, key=lambda k: (k not in ("file", "project_id"), k))
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def main():
    for _s in (sys.stdout, sys.stderr):  # Windows cp950 主控台：無法顯示的字元改成 ?
        _s.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("selfreport")
    s.add_argument("inputs", nargs="+")
    s.add_argument("--out", default="data/selfreported_pubs.csv")
    s.add_argument("--window", type=int, default=4000, help="段落標題後擷取字數")
    s.set_defaults(func=cmd_selfreport)
    s = sub.add_parser("openalex")
    s.add_argument("projects")
    s.add_argument("--out", default="data/openalex_candidates.csv")
    s.add_argument("--mailto", help="OpenAlex polite pool 聯絡信箱（建議填）")
    s.add_argument("--per-query", type=int, default=5)
    s.add_argument("--lag-years", type=int, default=4, help="計畫年度後幾年內的發表")
    s.add_argument("--delay", type=float, default=0.2)
    s.set_defaults(func=cmd_openalex)
    a = ap.parse_args()
    a.func(a)


if __name__ == "__main__":
    main()
