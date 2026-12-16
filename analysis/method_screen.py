#!/usr/bin/env python3
"""
從成果報告全文擷取：
  * 封面：核定編號（MOE-114-TPRGE-1052-006Y1 或舊式 PGE1143679）、繳交日期、公開方式、
          協同主持人、AI 倫理聲明是否勾選
  * 摘要（舊格式才有）
  * 「研究設計與方法」段落（114 年度格式無摘要，研究取向主要由此判斷）
  * 本文中的統計量字串數（t(、F(、p<、顯著…）→ 推論統計線索
並以「標題＋摘要＋方法段落」判斷研究取向（quantitative / mixed / qualitative / unclear）。

依 2026-12 實際報告（data/abstracts.jsonl 的 17 份試跑）修訂：
  - 114 格式：封面 → AI 使用聲明 → 本文（研究動機與目的、研究問題、文獻探討、研究設計與方法、
    教學暨研究成果、建議與省思）→ 參考文獻 → 附件；沒有摘要。
  - AI 使用聲明的範本文字含「統計分析」等詞，必須排除在分類文字之外。

這是 *篩選*；敏感度需以人工編碼樣本驗證（docs/research_plan.md §3）。

單獨使用：
  uv run python analysis/method_screen.py data/pdfs --out data/screen_local.jsonl
  uv run python analysis/method_screen.py --reclassify data/abstracts.jsonl --out data/method_screen.csv
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import unicodedata
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CODEBOOK = ROOT / "codebook" / "design_model_fit.yaml"

CHECKED = "■▓☑✓✔☒VvＶ"
UNCHECKED = "□☐"

CODE_RE = re.compile(r"(MOE\s*-\s*\d{3}\s*-\s*[A-Z]{3,8}\s*-\s*[A-Z0-9]{3,6}\s*-\s*\d{2,4}\s*Y\s*\d)")
OLD_CODE_RE = re.compile(r"(?:核定|計畫)編號[^\n:：]{0,30}[:：]\s*(P[A-Z]{1,4}\d{7})|\b(P[A-Z]{1,4}\d{7})\b")
SUBMIT_RE = re.compile(r"繳交報告日期[^\n:：]{0,40}[:：]\s*(\d{4})\s*[年./-]\s*(\d{1,2})\s*[月./-]\s*(\d{1,2})")
PUBLISH_RE = re.compile(r"公開日期\s*[:：]?\s*(\S)\s*立即公開\s*(\S)\s*延後公開")
PUBLISH_ONE_RE = re.compile(r"公開日期\s*[:：]?\s*(立即公開|延後公開)")  # 只留下一個選項、無勾選框
COPI_RE = re.compile(r"協同主持人\s*(?:\(Co-Principal Investigator\))?\s*[:：]\s*(.{0,40}?)\s*(?:執行機構|\n|$)")
AI_BOX_RE = re.compile(r"倫理聲明\s*(\S)\s*本成果報告撰寫若使用")

ABS_HEAD = re.compile(r"(?m)^\s*(?:中\s*文\s*)?摘\s*要\s*(?:\(?Abstract\)?)?\s*[:：]?\s*$")
ZH_KW = re.compile(r"關\s*鍵\s*(?:詞|字|詞彙)\s*[:：]?")
EN_HEAD = re.compile(r"(?m)^\s*(?:A\s*B\s*S\s*T\s*R\s*A\s*C\s*T|Abstract)\s*[:：]?\s*$")
EN_KW = re.compile(r"\bKey\s*-?\s*words?\s*[:：]?", re.I)

NUM = r"(?:\d{1,2}\s*[.、．]\s*|[（(]\s*[一二三四五六七八九十]+\s*[)）]\s*|[一二三四五六七八九十]+\s*、\s*|[壹貳參肆伍陸柒捌]\s*、\s*|第[一二三四五六七八九十]+章\s*)"
METHOD_HEAD = re.compile(NUM + r"?(研究設計與執行方法|研究設計與方法|研究方法與設計|研究設計及方法|研究方法與步驟|研究設計|研究方法|"
                         r"教學設計與研究方法|Research\s+(?:Design|Method(?:ology)?))")
END_HEAD = re.compile(NUM + r"?(教學暨研究成果|教學及研究成果|研究成果|教學成果|研究結果|結果與討論|"
                      r"建議與省思|結論與建議|參考文獻|References|Teaching and Research Outcomes)")
SECTION_LINE = re.compile(r"(?m)^\s*" + NUM + r"\S")  # 行首、帶編號的章節標題（摘要的結束點）
BODY_START = re.compile(r"研究動機|一、\s*本文|Research Motive")
TOC_DOTS = re.compile(r"(\.{4,}|…{2,}|．{3,}|·{4,})")
STAT_RE = re.compile(r"\b[tFZ]\s*[\(（]\s*\d|\b[tFZ]\s*[=＝]\s*-?\d|\bp\s*[<=＜＝≦≤]\s*0?\.\d|χ\s*2|η\s*2|η²|"
                     r"Cohen'?s?\s*d", re.I)


# --------------------------------------------------------------------------- 文字
def pdf_text(data: bytes | Path, max_pages: int = 0) -> tuple[str, int]:
    """優先用 pypdfium2（快）；失敗再用 pdfplumber。max_pages=0 表示全部。"""
    try:
        import pypdfium2 as pdfium
        pdf = pdfium.PdfDocument(data if isinstance(data, (bytes, bytearray)) else str(data))
        n = len(pdf)
        k = n if not max_pages else min(n, max_pages)
        parts = []
        for i in range(k):
            pg = pdf[i]
            parts.append(pg.get_textpage().get_text_bounded())
        pdf.close()
        return "\n".join(parts).replace("\r\n", "\n").replace("\r", "\n"), n
    except Exception:
        import pdfplumber
        src = io.BytesIO(data) if isinstance(data, (bytes, bytearray)) else data
        with pdfplumber.open(src) as pdf:
            n = len(pdf.pages)
            pages = pdf.pages if not max_pages else pdf.pages[:max_pages]
            return "\n".join((pg.extract_text() or "") for pg in pages), n


def nfkc(t: str) -> str:
    """PDF 抽出的文字常含 CJK 相容表意字（U+F900–FAFF，例如「立」U+F9F7），
    外觀相同但字串比對不到；NFKC 會轉回標準字。全形標點也會轉半形（規則已同時接受兩者）。"""
    return unicodedata.normalize("NFKC", t)


def squash(t: str) -> str:
    t = t.replace("　", " ")
    t = re.sub(r"[ \t]+", " ", t)
    return re.sub(r"(?<=[一-鿿，。、；：）])\n(?=[一-鿿，。、；：（(「])", "", t).strip()


def _box(ch: str | None) -> str | None:
    """勾選符號變體極多（■▓☑◼、Wingdings 私用區字元…），故「非空框即視為勾選」。"""
    if not ch:
        return None
    return "unchecked" if ch in UNCHECKED else "checked"


# --------------------------------------------------------------------------- 封面
def parse_cover(text: str) -> dict:
    head = text[:4000]
    one = re.sub(r"\s+", " ", head)
    m = CODE_RE.search(one)
    if m:
        code = re.sub(r"\s+", "", m.group(1))
    else:
        mo = OLD_CODE_RE.search(one)
        code = (mo.group(1) or mo.group(2)) if mo else None
    parts = {}
    if code and code.startswith("MOE-"):
        p = code.split("-")  # MOE-114-TPRGE-1052-006Y1
        parts = {"code_year": p[1], "code_domain": p[2], "code_unit": p[3], "code_serial_term": p[4]}
    sd = SUBMIT_RE.search(one)
    pub = PUBLISH_RE.search(one)
    publish = None
    if pub:
        a, b = _box(pub.group(1)), _box(pub.group(2))
        publish = "immediate" if a == "checked" and b != "checked" else \
                  "delayed" if b == "checked" and a != "checked" else f"{a}/{b}"
    if not pub:
        one_opt = PUBLISH_ONE_RE.search(one)
        if one_opt:
            publish = "immediate" if one_opt.group(1) == "立即公開" else "delayed"
    copi = COPI_RE.search(one)
    copi_v = copi.group(1).strip(" ：:") if copi else None
    ai = AI_BOX_RE.search(re.sub(r"\s+", " ", text[:12000]))
    return {
        "project_code": code, **parts,
        "submit_date": f"{sd.group(1)}-{int(sd.group(2)):02d}-{int(sd.group(3)):02d}" if sd else None,
        "publish_choice": publish,
        "co_pi": copi_v,
        "has_co_pi": None if copi_v is None else not (copi_v in ("", "無", "None", "none", "N/A", "-")),
        "ai_ethics_box": _box(ai.group(1)) if ai else None,
    }


# --------------------------------------------------------------------------- 摘要（舊格式）
def _abstract(text: str, head: re.Pattern, kw: re.Pattern, stop: list[re.Pattern], limit: int) -> tuple[str, str]:
    for m in head.finditer(text):
        seg = text[m.end(): m.end() + limit]
        if TOC_DOTS.search(seg[:120]):
            continue
        cut = len(seg)
        for s in [kw, *stop]:
            mm = s.search(seg)
            if mm and mm.start() < cut:
                cut = mm.start()
        body = squash(seg[:cut])
        if len(body) < 30:
            continue
        k = kw.search(seg)
        kws = ""
        if k:
            kws = re.split(r"\n\s*\n|\n(?=\S{0,8}[：:])", seg[k.end(): k.end() + 200])[0]
            for s in stop:
                mm = s.search(kws)
                if mm:
                    kws = kws[: mm.start()]
        return body, squash(kws).strip(" :：")
    return "", ""


# --------------------------------------------------------------------------- 方法段落
def method_section(text: str, limit: int = 15000) -> str:
    """找「研究設計與方法」標題到下一個大標（研究成果/建議/參考文獻）之間的文字。
       目錄與正文中的順帶提及會產生多個候選：排除目錄、過短者，偏好有編號者，再取最長。"""
    cands = []
    for m in METHOD_HEAD.finditer(text):
        seg = text[m.end(): m.end() + limit]
        if TOC_DOTS.search(seg[:150]):
            continue
        e = END_HEAD.search(seg, 20)
        body = seg[: e.start()] if e else seg[:6000]
        if len(body.strip()) < 60:
            continue
        numbered = bool(re.match(NUM, m.group(0)))
        line_start = m.start() == 0 or text[m.start() - 1] == "\n"
        cands.append((numbered, line_start, bool(e), len(body), body))
    if not cands:
        return ""
    # 有編號（如「4. 研究設計與方法」）的標題才是真正的章節；沒有時才退而用行首標題，再不然才用正文中的提及
    for key in (0, 1):
        sub = [c for c in cands if c[key]]
        if sub:
            cands = sub
            break
    cands.sort(key=lambda x: (x[2], x[3]), reverse=True)
    return squash(cands[0][4])


def body_text(text: str) -> str:
    """跳過封面與 AI 使用聲明（其範本含「統計分析」等字），從研究動機開始。"""
    m = BODY_START.search(text, 300)
    return text[m.start():] if m else text[1500:]


def extract_report(text: str) -> dict:
    text = nfkc(text)
    cover = parse_cover(text)
    # 摘要內文常提到「研究方法」「研究動機」，不能拿來當結束點；只用英文摘要標題與行首編號章節
    zh, zh_kw = _abstract(text, ABS_HEAD, ZH_KW, [EN_HEAD, SECTION_LINE], 3000)
    en, en_kw = _abstract(text, EN_HEAD, EN_KW, [SECTION_LINE], 4000)
    body = body_text(text)
    meth = method_section(body)
    n_stats = len(STAT_RE.findall(body))
    return {
        **cover,
        "zh_abstract": zh, "zh_keywords": zh_kw, "en_abstract": en, "en_keywords": en_kw,
        "abstract_found": bool(zh or en),
        "method_text": meth[:6000],
        "method_found": bool(meth),
        "method_chars": len(meth),
        "n_stat_strings": n_stats,
        # 方法段落找不到時，用本文前 6000 字（已排除封面與 AI 聲明）分類
        "fallback_text": "" if meth else squash(body[:6000]),
    }


extract_front = extract_report  # 舊名稱相容


# --------------------------------------------------------------------------- 分類
LABELS = ("inferential", "descriptive", "qualitative", "unclear")


def load_cues() -> dict:
    cb = yaml.safe_load(CODEBOOK.read_text(encoding="utf-8"))
    comp = lambda v: re.compile("|".join(v), re.I)
    return {"screen": {k: comp(v) for k, v in cb["method_screen"].items()},
            "design": [(k, comp(v)) for k, v in cb["design_guess"].items()]}


def classify(title: str, rep: dict, cues: dict) -> dict:
    """method_label：
         inferential  有推論統計（量化設計—模型分析的主要對象）
         descriptive  有量化資料（問卷/測驗）但只有描述統計
         qualitative  只有質性資料
         unclear      都沒有線索
       has_qual 另外記錄（多數報告量質並用）。"""
    src = "method_section" if rep.get("method_text") else ("abstract" if rep.get("abstract_found")
                                                           else "body_fallback")
    blob = "\n".join([title or "", rep.get("zh_abstract", ""), rep.get("zh_keywords", ""),
                      rep.get("en_abstract", ""), rep.get("method_text", ""), rep.get("fallback_text", "")])
    sc = cues["screen"]
    hits = {k: sorted({m.group(0) for m in p.finditer(blob)}) for k, p in sc.items()}
    n_stats = rep.get("n_stat_strings") or 0
    inferential = bool(hits["quant_inferential"]) or n_stats >= 2
    quant_data = bool(hits["quant_data"] or hits["quant_descriptive"])
    quant_level = "inferential" if inferential else ("descriptive" if quant_data else "none")
    has_qual = bool(hits["qual"])
    label = quant_level if quant_level != "none" else ("qualitative" if has_qual else "unclear")
    meth = rep.get("method_text") or rep.get("fallback_text") or ""
    dhits = [k for k, p in cues["design"] if p.search(meth)]
    return {
        "method_label": label,
        "quant_level": quant_level,
        "has_qual": has_qual,
        "design_guess": dhits[0] if dhits else None,
        "design_cues": ";".join(dhits),
        "screen_source": src,
        "inferential_hint": inferential,  # 舊欄位名稱相容
        "cues": "; ".join(f"{k}:{'/'.join(v)}" for k, v in hits.items() if v),
    }


# --------------------------------------------------------------------------- CLI
def main():
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inputs", nargs="*", help="PDF/TXT 檔或資料夾")
    ap.add_argument("--reclassify", help="對既有 abstracts.jsonl 用目前的關鍵詞表重新分類（不重新擷取）")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    cues = load_cues()
    rows = []
    if a.reclassify:
        for l in Path(a.reclassify).read_text(encoding="utf-8").splitlines():
            if l.strip():
                r = json.loads(l)
                if not r.get("error"):
                    r.update(classify(r.get("projectName", ""), r, cues))
                rows.append(r)
    else:
        files = []
        for x in map(Path, a.inputs):
            files += (sorted(x.glob("*.pdf")) + sorted(x.glob("*.txt"))) if x.is_dir() else [x]
        for f in files:
            if f.suffix.lower() == ".txt":
                text, n = f.read_text(encoding="utf-8"), None
            else:
                text, n = pdf_text(f)
            rep = extract_report(text)
            r = {"file": f.name, "n_pages": n, **rep}
            r.update(classify("", rep, cues))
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
    print(Counter(r.get("method_label") for r in rows), "→", out)


if __name__ == "__main__":
    main()
