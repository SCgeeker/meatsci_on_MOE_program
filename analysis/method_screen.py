#!/usr/bin/env python3
"""
從成果報告前幾頁擷取「計畫編號、中英文摘要、關鍵詞」，並以標題＋摘要判斷研究取向
（量化 / 混合 / 質性 / 無法判斷）。

這是 *篩選*：摘要常不寫統計方法，因此
  * 分類規則偏向「寧可多留」：只要有量化線索就不算質性；
  * 「unclear」的報告也建議保留全文，由後續全文預篩（prescreen_reports.py）判斷；
  * 篩選的敏感度需以人工編碼的樣本驗證（見 docs/research_plan.md §3）。

關鍵詞表在 codebook/design_model_fit.yaml 的 method_screen 區段。

單獨使用（對已下載的 PDF 或 abstracts.jsonl 重新分類）：
  uv run python analysis/method_screen.py data/pdfs --out data/abstracts_local.jsonl
  uv run python analysis/method_screen.py --reclassify data/abstracts.jsonl --out data/method_screen.csv
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CODEBOOK = ROOT / "codebook" / "design_model_fit.yaml"

ZH_HEAD = re.compile(r"(?:中\s*文\s*)?摘\s*要")
ZH_KW = re.compile(r"關\s*鍵\s*(?:詞|字|詞彙)\s*[:：]?")
EN_HEAD = re.compile(r"\bA\s*B\s*S\s*T\s*R\s*A\s*C\s*T\b|\bAbstract\b")
EN_KW = re.compile(r"\bKey\s*-?\s*words?\s*[:：]?", re.I)
SECTION_HEAD = re.compile(r"\n\s*(?:[壹貳參肆伍陸柒捌玖拾]、|[一二三四五六七八九十]、|第[一二三四五六七八九十]+章|"
                          r"I{1,3}\.|1\.\s|目\s*錄|本文|研究動機)")
TOC_LINE = re.compile(r"(\.{4,}|…{2,}|．{3,}|·{4,})\s*\d+\s*$", re.M)
CODE_RE = re.compile(r"計畫編號\s*[:：]?\s*([A-Z]{2,5}\s*\d{5,9})")
CODE_FALLBACK = re.compile(r"\b(P[A-Z]{1,4}\d{7})\b")


# --------------------------------------------------------------------------- 文字
def pdf_text(data: bytes | Path, max_pages: int = 8) -> tuple[str, int]:
    import pdfplumber
    src = io.BytesIO(data) if isinstance(data, (bytes, bytearray)) else data
    with pdfplumber.open(src) as pdf:
        n = len(pdf.pages)
        parts = [(pg.extract_text() or "") for pg in pdf.pages[:max_pages]]
    return "\n".join(parts), n


def normalise(t: str) -> str:
    t = t.replace("　", " ").replace("\r", "")
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"(?<=[一-鿿，。、；：])\n(?=[一-鿿，。、；：（(「])", "", t)
    return t


def _segment(text: str, head: re.Pattern, stops: list[re.Pattern], limit: int) -> str:
    """取 head 之後到第一個 stop 之前的文字；有多個 head（例如目錄）時取最長且非目錄的那段。"""
    best = ""
    for m in head.finditer(text):
        seg = text[m.end(): m.end() + limit]
        cut = len(seg)
        for s in stops:
            mm = s.search(seg)
            if mm and mm.start() < cut:
                cut = mm.start()
        seg = seg[:cut].strip(" :：\n")
        if TOC_LINE.search(seg[:200]):  # 目錄行
            continue
        if len(seg) > len(best):
            best = seg
    return best


def _keywords(text: str, head: re.Pattern, stops: list[re.Pattern]) -> str:
    m = None
    for m in head.finditer(text):
        pass  # 取最後一個（避免目錄）
    if not m:
        return ""
    seg = text[m.end(): m.end() + 200]
    seg = re.split(r"\n\s*\n|\n(?=\S{0,6}[：:])", seg)[0]
    for s in stops:
        mm = s.search(seg)
        if mm:
            seg = seg[: mm.start()]
    return seg.strip(" :：\n")


def extract_front(text: str) -> dict:
    t = normalise(text)
    code = CODE_RE.search(t) or CODE_FALLBACK.search(t)
    zh = _segment(t, ZH_HEAD, [ZH_KW, EN_HEAD, SECTION_HEAD], 3000)
    en = _segment(t, EN_HEAD, [EN_KW, SECTION_HEAD], 4000)
    return {
        "project_code": re.sub(r"\s+", "", code.group(1)) if code else None,
        "zh_abstract": zh,
        "zh_keywords": _keywords(t, ZH_KW, [EN_HEAD]),
        "en_abstract": en,
        "en_keywords": _keywords(t, EN_KW, [SECTION_HEAD]),
        "abstract_found": bool(zh or en),
        # 找不到摘要時保留前段文字供分類（去掉封面常見的表格雜訊後取 2500 字）
        "front_text": "" if (zh or en) else t[:2500],
    }


# --------------------------------------------------------------------------- 分類
def load_cues() -> dict[str, re.Pattern]:
    cb = yaml.safe_load(CODEBOOK.read_text(encoding="utf-8"))["method_screen"]
    return {k: re.compile("|".join(v), re.I) for k, v in cb.items()}


def classify(title: str, front: dict, cues: dict[str, re.Pattern]) -> dict:
    blob = "\n".join([title or "", front.get("zh_abstract", ""), front.get("zh_keywords", ""),
                      front.get("en_abstract", ""), front.get("en_keywords", ""), front.get("front_text", "")])
    hits = {k: sorted({m.group(0) for m in p.finditer(blob)}) for k, p in cues.items()}
    nq = len(hits["quant_design"]) + len(hits["quant_analysis"])
    nl = len(hits["qual"])
    if hits["mixed"] or (nq and nl):
        label = "mixed"
    elif nq:
        label = "quantitative"
    elif nl:
        label = "qualitative"
    else:
        label = "unclear"
    return {
        "method_label": label,
        "inferential_hint": bool(hits["quant_analysis"]),  # 摘要提到統計檢定/顯著 → 很可能有推論統計
        "n_quant_cues": nq,
        "n_qual_cues": nl,
        "cues": "; ".join(f"{k}:{'/'.join(v)}" for k, v in hits.items() if v),
    }


# --------------------------------------------------------------------------- CLI
def main():
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inputs", nargs="*", help="PDF 檔或資料夾")
    ap.add_argument("--reclassify", help="對既有 abstracts.jsonl 用目前的關鍵詞表重新分類")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    cues = load_cues()
    rows = []
    if a.reclassify:
        for l in Path(a.reclassify).read_text(encoding="utf-8").splitlines():
            if l.strip():
                r = json.loads(l)
                r.update(classify(r.get("projectName", ""), r, cues))
                rows.append(r)
    else:
        files = []
        for x in map(Path, a.inputs):
            files += sorted(x.glob("*.pdf")) if x.is_dir() else [x]
        for f in files:
            text, n = pdf_text(f)
            fr = extract_front(text)
            r = {"file": f.name, "n_pages": n, **fr}
            r.update(classify("", fr, cues))
            rows.append(r)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.suffix == ".csv":
        keys = list(dict.fromkeys(k for r in rows for k in r))
        with out.open("w", newline="", encoding="utf-8-sig") as fh:
            w = csv.DictWriter(fh, fieldnames=keys)
            w.writeheader()
            w.writerows(rows)
    else:
        out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    from collections import Counter
    print(Counter(r["method_label"] for r in rows), "→", out)


if __name__ == "__main__":
    main()
