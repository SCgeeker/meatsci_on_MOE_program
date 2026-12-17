#!/usr/bin/env python3
"""
從成果報告全文擷取：
  * 封面：核定編號（MOE-114-TPRGE-1052-006Y1 或舊式 PGE1143679）、繳交日期、公開方式、
          協同主持人、AI 倫理聲明是否勾選
  * 摘要（舊格式才有）
  * 「研究設計與方法」段落（114 年度格式無摘要，研究取向主要由此判斷）
  * 本文中的統計量字串數（t(、F(、p<、顯著…）→ 推論統計線索
並以「標題＋摘要＋方法段落」及方法起點至參考文獻的統計用語，判斷研究取向（inferential / descriptive / qualitative / unclear）。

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
from collections import Counter
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CODEBOOK = ROOT / "codebook" / "design_model_fit.yaml"

EXTRACT_VERSION = "0.1.1"  # 擷取規則版本；改動擷取規則就要更新，並以新的 --out 重新擷取

CHECKED = "■▓☑✓✔☒VvＶ"
UNCHECKED = "□☐"

CODE_RE = re.compile(r"(MOE\s*-\s*\d{3}\s*-\s*[A-Z]{3,8}\s*-\s*[A-Z0-9]{3,6}\s*-\s*\d{2,4}\s*Y\s*\d)")
# 中文字屬於 \w，\b 在中文旁不成立，故一律用 (?<![A-Za-z…]) 這類明確邊界。
# 6 碼編號（107 年度）與「年度-99-ZZ-999-99」型只在「編號」標籤之後才採用，避免誤認其他代號。
OLD_CODE_RE = re.compile(r"(?:核定|計畫)編號[^:：]{0,30}?[:：]?\s*(P[A-Z]{1,4}\d{6,7}(?!\d)|\d{3}-\d{2}-[A-Z]{2}-\d{3}-\d{2})"
                         r"|(?<![A-Za-z0-9])(P[A-Z]{1,4}\d{7})(?!\d)")
SUBMIT_RE = re.compile(r"繳交報告日期[^:：]{0,40}[:：]\s*(.{0,30})")
DATE_PREFIX = re.compile(r"^\s*(?:中\s*華\s*)?(?:民\s*國|西\s*元)?\s*")  # 日期須緊接冒號，空白欄才不會抓到後文的執行期間
DATE_RE = re.compile(r"(\d{4}|\d{3})\s*[年./-]\s*(\d{1,2})(?!\d)(?:\s*[月./-]\s*(\d{1,2})(?!\d))?")
ZH_DATE_RE = re.compile(r"([一二三四五六七八九〇○零]{3,4})\s*年\s*(十[一二]?|[一二三四五六七八九])\s*月"
                        r"(?:\s*([二三]?十[一二三四五六七八九]?|[一二三四五六七八九])\s*日)?")
PUBLISH_RE = re.compile(r"公開日期\s*[:：]?\s*(\S)\s*立即公開\s*(\S)\s*延後公開")
PUBLISH_ONE_RE = re.compile(r"公開日期\s*[:：]?\s*(立即公開|延後公開)")  # 只留下一個選項、無勾選框
COPI_RE = re.compile(r"(?:協同|共同)主持人\s*(?:\(Co-Principal Investigator\))?\s*[:：]\s*(.{0,40}?)\s*(?:執行機構|\n|$)")
NO_COPI_RE = re.compile(r"^(?:無|None|N\s*/?\s*A|-)?\s*(?:[(（].*)?$", re.I)
AI_BOX_RE = re.compile(r"倫理聲明\s*(\S)\s*本成果報告撰寫若使用")

ABS_HEAD = re.compile(r"(?m)^\s*(?:中\s*文\s*)?摘\s*要\s*(?:\(?Abstract\)?)?\s*[:：]?\s*$")
ZH_KW = re.compile(r"關\s*鍵\s*(?:詞|字|詞彙)\s*[:：]?")
EN_HEAD = re.compile(r"(?m)^\s*(?:A\s*B\s*S\s*T\s*R\s*A\s*C\s*T|Abstract)\s*[:：]?\s*$")
EN_KW = re.compile(r"\bKey\s*-?\s*words?\s*[:：]?", re.I)

NUM = (r"(?:\d{1,2}(?:\.\d{1,2})+\s*|\d{1,2}\s*[.、．]\s*|[（(]\s*[一二三四五六七八九十]+\s*[)）]\s*、?\s*|[一二三四五六七八九十]+\s*[、.．]\s*|"
       r"[壹貳參叁肆伍陸柒捌]\s*[、.．]\s*|第[一二三四五六七八九十]+章\s*)")
METHOD_HEAD = re.compile(NUM + r"?(研究設計與執行方法|研究設計與方法|研究方法與設計|研究設計及方法|研究方法與步驟|研究設計|研究方法|"
                         r"教學設計與研究方法|Research\s+(?:Design|Method(?:ology)?))")
# 章節結束標題：必須在行首，且關鍵詞後只能是行尾、頁碼、括號、冒號、空白接英文或重複標題。
# 內文提及（「…再根據／研究結果進行滾動修正」）不符合；無編號者另由 _is_heading() 檢查前一行。
_END_TAIL = (r"(?:\s*[與及暨和]?\s*(?:分析|討論|省思|反思|建議|檢討|評估|說明|呈現|探討|貢獻))?"
             r"[ \t]*(?=$|\d{1,3}[ \t]*$|[:：]|[(（](?!\s*p\.)|[A-Za-z]|(?:教學|研究|結果))")
RESULT_KW = r"教學(?:成效|成果|實踐)?[暨及與和]研究(?:成果|結果)|研究成果|教學成果|研究結果|結果與討論|Teaching and Research Outcomes"
REF_KW = r"參考文獻|參考資料|References"
END_HEAD = re.compile(r"(?m)^[ \t]*(?P<num>" + NUM + r")?(?:" + RESULT_KW + r"|建議與省思|結論與建議|" + REF_KW + r")"
                      + _END_TAIL)
RESULT_HEAD = re.compile(r"(?m)^[ \t]*(?P<num>" + NUM + r")?(?:" + RESULT_KW + r")" + _END_TAIL)
REF_HEAD = re.compile(r"(?m)^[ \t]*(?P<num>" + NUM + r")?(?:" + REF_KW + r")" + _END_TAIL)
SENT_END = "。.!?！？:：;；)）」』"
TOC_LINE = re.compile(r"(?:\.{4,}|…{2,}|[-－—_]{6,}|\D\s*\d{1,3}$)")  # 目錄行：點線、破折號或行尾頁碼
PAGE_LINE = re.compile(r"^\s*(?:第?\s*[\dIVXivx]{1,4}\s*頁?|[-–]\s*\d{1,3}\s*[-–])?\s*$")
SECTION_LINE = re.compile(r"(?m)^\s*" + NUM + r"\S")  # 行首、帶編號的章節標題（摘要的結束點）
BODY_START = re.compile(r"研究動機|一、\s*本文|Research Motive")
TOC_DOTS = re.compile(r"(\.{4,}|…{2,}|．{3,}|·{4,}|[-－—_]{6,})")
_STAT_NUM = r"[-−]?\s*\d*\.?\d"
STAT_RE = re.compile(
    r"(?<![A-Za-z0-9&])[tFZ]\s*[\(（]\s*\d+(?:\.\d+)?\s*(?:[,，]\s*\d+(?:\.\d+)?\s*)?[\)）]"  # t(35)、F(1, 39)
    r"|(?<![A-Za-z0-9&])[tFZ]\s*值?\s*[=＝為]\s*" + _STAT_NUM +                                   # t = −2.31、t值為2.3
    r"|(?<![A-Za-z0-9&])p\s*值?\s*(?:[<>=＜＞＝≦≤≧≥]|為|小於|大於)\s*0?\.\d"                      # p值<.05
    r"|χ\s*2|η\s*2|η²|Cohen'?s?\s*d\b", re.I)

# 成果段落的統計用語：嚴格／寬鬆（有顯著差異等）清單在編碼本 stat_tests 與 body_screen；這裡的觸發詞只決定保留哪些片段
SNIPPET_TRIGGER = re.compile(r"檢定|考驗|顯著|Sig\.|變異數|迴歸|回歸|ANOVA|ANCOVA|[tF]-?\s?test|signific|regression", re.I)
SNIPPET_PAD = 40
MAX_SNIPPETS = 80
SUSPECT_CHARS = 8000  # 方法段落超過此長度多半吃進成果章節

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
def _zh_num(z: str) -> int:
    """一一○ → 110；十二 → 12；二十一 → 21。"""
    d = {c: i for i, c in enumerate("〇一二三四五六七八九")} | {"○": 0, "零": 0}
    if "十" in z:
        a, b = z.split("十", 1)
        return (d[a] if a else 1) * 10 + (d[b] if b else 0)
    return int("".join(str(d[c]) for c in z))


def parse_date(m: re.Match | None) -> tuple[str | None, str | None]:
    """回傳 (日期, 精度)。接受西元、民國、中文數字；只有年月時精度為 month。"""
    raw = DATE_PREFIX.sub("", m.group(1)) if m else ""
    num, zh = DATE_RE.match(raw), ZH_DATE_RE.match(raw)
    if num:
        y, mo, d = (int(x) if x else None for x in num.groups())
    elif zh:
        y, mo, d = (_zh_num(x) if x else None for x in zh.groups())
    else:
        return None, None
    y += 1911 if y < 1000 else 0
    if not (2018 <= y <= 2035 and 1 <= mo <= 12 and (d is None or 1 <= d <= 31)):
        return None, None
    return (f"{y}-{mo:02d}-{d:02d}", "day") if d else (f"{y}-{mo:02d}", "month")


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
    sd, sd_prec = parse_date(SUBMIT_RE.search(one))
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
        "submit_date": sd,
        "submit_date_precision": sd_prec,  # day / month；month 不可拿來算遲交天數
        "publish_choice": publish,
        "publish_field_present": bool(re.search(r"立即公開|延後公開", one)),  # 107 年度封面沒有此欄
        "co_pi": copi_v,
        "has_co_pi": None if copi_v is None else not NO_COPI_RE.match(copi_v),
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
@lru_cache(maxsize=4)
def _running_heads(text: str) -> frozenset[str]:
    """重複出現的頁首／頁尾（數字視為相同）；以句末標點結尾者是內文，不算。"""
    n = Counter(re.sub(r"\d+", "#", l.strip()) for l in text.split("\n"))
    return frozenset(l for l, c in n.items() if c >= 2 and len(l) >= 6 and l[-1] not in SENT_END)


def _is_heading(text: str, m: re.Match) -> bool:
    """有編號的標題直接採用；無編號者可能只是 PDF 折行後落在行首的內文，
       故往前略過空行、頁碼與頁首，前一行若是沒有句末標點的長行（折行）就不採用。"""
    if m.group("num"):
        return True
    heads = _running_heads(text)
    for line in reversed(text[: m.start()].split("\n")):
        line = line.strip()
        if PAGE_LINE.match(line) or re.sub(r"\d+", "#", line) in heads:
            continue
        return len(line) < 20 or line[-1] in SENT_END
    return True


def _line_at(text: str, pos: int) -> str:
    return text[pos: (text.find("\n", pos) + 1 or len(text) + 1) - 1].strip()


def _in_toc(text: str, pos: int) -> bool:
    """本行與下一行都像目錄（行尾頁碼或點線）才算；單獨一行「參考文獻 14」是頁碼黏在真標題後。"""
    lines = [l for l in text[pos: pos + 400].split("\n") if l.strip()][:2]
    return len(lines) == 2 and all(TOC_LINE.search(l.strip()) for l in lines)


def _find_heading(pat: re.Pattern, text: str, pos: int = 0, skip_toc: bool = False) -> re.Match | None:
    return next((m for m in pat.finditer(text, pos) if _is_heading(text, m)
                 and not (skip_toc and _in_toc(text, m.start()))), None)


def _find_end(text: str, pos: int) -> re.Match | None:
    """方法段落的結束標題。緊接在標題後的無編號「研究結果」多半是流程圖文字，略過。"""
    return next((m for m in END_HEAD.finditer(text, pos) if _is_heading(text, m)
                 and (m.group("num") or m.start() - pos >= 120)), None)


def locate_method(text: str, limit: int = 15000) -> dict | None:
    """找「研究設計與方法」標題到下一個大標（研究成果/建議/參考文獻）之間的範圍。
       目錄與正文中的順帶提及會產生多個候選：排除目錄、過短者，偏好有編號者，再取最長。"""
    cands = []
    for m in METHOD_HEAD.finditer(text):
        if TOC_DOTS.search(text[m.end(): m.end() + 150]):
            continue
        e = _find_end(text, m.end() + 1)
        if e and e.start() - m.end() > limit:
            e = None
        end = e.start() if e else min(len(text), m.end() + 6000)
        body = text[m.end(): end]
        if len(body.strip()) < 60:
            continue
        numbered = bool(re.match(NUM, m.group(0)))
        line_start = m.start() == 0 or text[m.start() - 1] == "\n"
        rule = "not_found" if not e else "numbered" if e.group("num") else "unnumbered"
        cands.append((numbered, line_start, bool(e), len(body), m.end(), end, rule,
                      _line_at(text, e.start())[:40] if e else None))
    if not cands:
        return None
    # 有編號（如「4. 研究設計與方法」）的標題才是真正的章節；沒有時才退而用行首標題，再不然才用正文中的提及
    for key in (0, 1):
        sub = [c for c in cands if c[key]]
        if sub:
            cands = sub
            break
    best = max(cands, key=lambda x: (x[2], x[3]))
    return {"start": best[4], "end": best[5], "end_rule": best[6], "end_heading": best[7]}


def analysis_region(body: str, loc: dict | None) -> tuple[str, bool]:
    """方法段落起點到參考文獻之間的文字（已合併折行）；排除文獻探討與附錄引述他人的統計結果。
       從方法「起點」開始，因為 method_text 只存前 6000 字。找不到方法段落時改從成果標題開始，再不然用全文。
       第二個回傳值表示起訖標題都有找到。"""
    if loc:
        start, after = loc["start"], loc["end"]
    else:
        r = _find_heading(RESULT_HEAD, body, 0, skip_toc=True)
        start = after = r.start() if r else 0
        loc = r
    ref = _find_heading(REF_HEAD, body, after, skip_toc=True)
    return squash(body[start: ref.start() if ref else len(body)]), bool(loc and ref)


def stat_snippets(region: str) -> tuple[list[str], bool]:
    """統計用語的前後文片段（供 classify 與 --reclassify 使用）。
       超過上限時先保留嚴格用語，並回報已截斷。"""
    res = load_cues()["body"]
    spans: list[tuple[int, int]] = []
    truncated = False
    for pat in (res["strict"], STAT_RE, res["weak"], SNIPPET_TRIGGER):
        for m in pat.finditer(region):
            if any(a <= m.start() and m.end() <= b for a, b in spans):
                continue
            if len(spans) >= MAX_SNIPPETS:
                truncated = True
                break
            b = m.end() + SNIPPET_PAD
            while "顯著" in region[max(0, b - 8): b + 1]:  # 不把「達到顯著｜提升」切斷，否則會誤判
                b += 8
            spans.append((max(0, m.start() - SNIPPET_PAD), b))
    return [region[a:b].replace("\n", " ") for a, b in sorted(spans)], truncated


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
    loc = locate_method(body)
    meth = squash(body[loc["start"]: loc["end"]]) if loc else ""
    region, bounded = analysis_region(body, loc)
    snips, truncated = stat_snippets(region)
    n_stats = len(STAT_RE.findall(region))
    suspect = not bounded or bool(loc) and (loc["end_heading"] is None or len(meth) > SUSPECT_CHARS
                             or bool(re.search(REF_KW, loc["end_heading"])))
    return {
        **cover,
        "zh_abstract": zh, "zh_keywords": zh_kw, "en_abstract": en, "en_keywords": en_kw,
        "abstract_found": bool(zh or en),
        "method_text": meth[:6000],
        "method_found": bool(meth),
        "method_chars": len(meth),
        "end_rule": loc["end_rule"] if loc else None,
        "end_heading": loc["end_heading"] if loc else None,
        "method_suspect": suspect,  # 段落過長、找不到起訖標題或停在參考文獻，需人工檢視
        "stat_snippets": snips,
        "snippets_truncated": truncated,
        "n_stat_strings": n_stats,
        # 方法段落找不到時，用本文前 6000 字（已排除封面與 AI 聲明）分類
        "fallback_text": "" if meth else squash(body[:6000]),
        "extract_version": EXTRACT_VERSION,
    }


def stale_versions(rows) -> set:
    """輸出檔中與目前擷取規則不同的版本（舊資料沒有版本，記為 None）；續傳前用來避免新舊混在同一檔。"""
    return {r.get("extract_version") for r in rows if not r.get("error")} - {EXTRACT_VERSION}


extract_front = extract_report  # 舊名稱相容


# --------------------------------------------------------------------------- 分類
LABELS = ("inferential", "descriptive", "qualitative", "unclear")


@lru_cache(maxsize=1)
def load_cues() -> dict:
    cb = yaml.safe_load(CODEBOOK.read_text(encoding="utf-8"))
    comp = lambda v: re.compile("|".join(v), re.I)
    tests = cb["stat_tests"]  # 檢定名稱清單，方法段落與本文片段共用
    screen, body = dict(cb["method_screen"]), dict(cb["body_screen"])
    screen["quant_inferential"] = tests + screen["quant_inferential"]
    body["strict"] = tests + body["strict"]
    return {"screen": {k: comp(v) for k, v in screen.items()},
            "body": {k: comp(v) for k, v in body.items()},
            "design": [(k, comp(v)) for k, v in cb["design_guess"].items()]}


def classify(title: str, rep: dict, cues: dict) -> dict:
    """method_label：
         inferential  有推論統計（量化設計—模型分析的主要對象）
         descriptive  有量化資料（問卷/測驗）但只有描述統計
         qualitative  只有質性資料
         unclear      都沒有線索
       has_qual 另外記錄（多數報告量質並用）。
       inferential_basis 記錄判定依據（分號分隔）：
         method         標題／摘要／方法段落寫到檢定方法
         stat_string    方法起點至參考文獻之間有 2 個以上統計量字串
         body_strict    同一範圍內寫到檢定方法、p 值或效果量
         body_weak      同一範圍內只寫「(無)顯著差異」之類，未說明檢定；敏感度分析時可排除"""
    src = "method_section" if rep.get("method_text") else ("abstract" if rep.get("abstract_found")
                                                           else "body_fallback")
    blob = "\n".join([title or "", rep.get("zh_abstract", ""), rep.get("zh_keywords", ""),
                      rep.get("en_abstract", ""), rep.get("method_text", ""), rep.get("fallback_text", "")])
    sc = cues["screen"]
    hits = {k: sorted({m.group(0) for m in p.finditer(blob)}) for k, p in sc.items()}
    n_stats = rep.get("n_stat_strings") or 0
    snips = rep.get("stat_snippets") or []  # 0.1.1 之前的 JSONL 沒有此欄
    basis = [k for k, ok in (
        ("method", hits["quant_inferential"]),
        ("stat_string", n_stats >= 2),
        ("body_strict", any(cues["body"]["strict"].search(x) for x in snips)),
        ("body_weak", any(cues["body"]["weak"].search(x) for x in snips)),
    ) if ok]
    inferential = bool(basis)
    quant_data = bool(hits["quant_data"] or hits["quant_descriptive"])
    quant_level = "inferential" if inferential else ("descriptive" if quant_data else "none")
    has_qual = bool(hits["qual"])
    label = quant_level if quant_level != "none" else ("qualitative" if has_qual else "unclear")
    meth = rep.get("method_text") or rep.get("fallback_text") or ""
    dhits = [k for k, p in cues["design"] if p.search(meth)]
    return {
        "method_label": label,
        "quant_level": quant_level,
        "inferential_basis": ";".join(basis),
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
            w.writerows({**r, "stat_snippets": " ‖ ".join(r.get("stat_snippets") or [])} if "stat_snippets" in keys else r
                        for r in rows)
    else:
        out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    print(Counter(r.get("method_label") for r in rows), "→", out)


if __name__ == "__main__":
    main()
