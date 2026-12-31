#!/usr/bin/env python3
"""
以符號寫出的統計結果擷取（p 值、檢定量、自由度、效果量），全程在本機執行，不連網、不用語言模型。

這是試驗，不是編碼結果，也不改動篩選規則 0.1.1：只沿用 method_screen.py 的文字擷取
（方法段落起點到參考文獻），另用本檔的正規表達式比對。作法參考 metacheck
（https://doi.org/10.5281/zenodo.20704755）的 extract_p_values()／extract_eq()，程式為自行撰寫。
讀不到的內容：圖片裡的表格、表格儲存格內沒有符號的數字、純文字敘述（例如「達顯著水準」）。

  uv run python analysis/symbol_extract.py extract data/pdfs_v011      # → data/symbol_extract.csv、symbol_items.jsonl
  uv run python analysis/symbol_extract.py summary                     # 只印彙總數字（可貼到公開的 issue）
  uv run python analysis/symbol_extract.py audit                       # 抽 50 份 → data/symbol_audit_items.csv、_reports.csv
  uv run python analysis/symbol_extract.py score                       # PI 填完抽查表後計算準確度
  uv run python analysis/symbol_extract.py audit-html data/pdfs_v011   # 抽查的 50 份各一頁標色 HTML → private_out/symbol_audit_html/

輸出都在 data/symbol_*，已列入 .gitignore；symbol_items.jsonl 與抽查表含報告原文片段，不可提交或貼到 issue。
audit-html 的頁面含報告全文，只能放在已被 git 忽略的資料夾（預設 private_out/），不可提交、同步或貼出。
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import random
import re
import subprocess
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import method_screen as ms  # noqa: E402
from method_screen import analysis_region, body_text, locate_method, nfkc, pdf_text  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
VERSION = "0.1"
SEED = 20261231  # 抽查樣本的亂數種子，抽樣後不可更改
PAD = 45         # 抽查表前後文字數
NUM = r"-?(?:\d+(?:,\d{3})*(?:\.\d+)?|\.\d+)"
L = r"(?<![A-Za-z])"  # Python 的 \b 在中文旁不成立，改用「前面不是英文字母」
OP = r"[<>=≤≥≦≧]"
VERBAL = {"為": "=", "是": "=", "等於": "=", "小於": "<", "低於": "<", "大於": ">", "高於": ">"}

P_RE = re.compile(rf"{L}[pP]\s*(?:值|-?\s*values?)?\s*({OP})\s*(0?\.\d+|0|1(?:\.0+)?)(?!\d)")
P_VERBAL_RE = re.compile(rf"{L}[pP]\s*(?:值|-?\s*values?)\s*(為|是|等於|小於|低於|大於|高於)\s*(0?\.\d+)(?!\d)")
TEST_RES = {
    "t": re.compile(rf"{L}t\s*值?\s*(\(\s*\d+(?:\.\d+)?\s*\))?\s*=\s*({NUM})"),
    "F": re.compile(rf"{L}F\s*值?\s*(\(\s*\d+(?:\.\d+)?\s*[,、]\s*\d+(?:\.\d+)?\s*\))?\s*=\s*({NUM})"),
    "chi2": re.compile(rf"(?:χ\s*2|卡方值?)\s*(\([^)]{{1,25}}\))?\s*=\s*({NUM})"),
    "r": re.compile(rf"{L}r\s*(\(\s*\d+\s*\))?\s*=\s*(-?0?\.\d+)(?!\d)"),
    "z": re.compile(rf"{L}[zZ]\s*值?\s*()=\s*({NUM})"),
}
ES_RES = {
    "d": re.compile(rf"{L}(?:Cohen\s*['’]?\s*s?\s*)?d\s*=\s*({NUM})"),
    "g": re.compile(rf"{L}(?:Hedges\s*['’]?\s*s?\s*)?g\s*=\s*({NUM})"),
    "eta2": re.compile(rf"(?:η\s*p?\s*2\s*p?|{L}(?:partial\s+)?eta\s*-?\s*squared?)\s*=\s*({NUM})", re.I),
    "omega2": re.compile(rf"ω\s*p?\s*2\s*p?\s*=\s*({NUM})"),
    "R2": re.compile(rf"{L}(?:adj(?:usted)?\.?\s*)?R\s*2\s*=\s*({NUM})"),
    "effect_zh": re.compile(rf"效果[量值]\s*(?:為|=|是)\s*({NUM})"),
}
SENT_END = re.compile(r"[。!?]|\.\s+[A-Z]")
FIELDS = ["file", "year", "id", "region_chars", "bounded", "n_p", "n_p_exact", "n_p_ineq", "n_p_zero",
          "n_p_nonsig", "n_p_note", "n_p_verbal", "n_t", "n_F", "n_chi2", "n_r", "n_z",
          "n_tF", "n_tF_df", "n_tF_es", "n_es", "es_kinds", "error", "version"]


def _num(s: str) -> float:
    return float(s.replace(",", ""))


def find_items(region: str) -> list[dict]:
    """region 必須已經過 NFKC。回傳依位置排序的比對結果。"""
    items = []
    for m in P_RE.finditer(region):
        note = "*" in region[max(0, m.start() - 4): m.start()]  # 表格附註「*p < .05」不是檢定結果
        items.append({"kind": "p", "start": m.start(), "end": m.end(), "text": m.group(0),
                      "comp": m.group(1), "value": _num(m.group(2)), "note": note, "verbal": False})
    for m in P_VERBAL_RE.finditer(region):
        items.append({"kind": "p", "start": m.start(), "end": m.end(), "text": m.group(0),
                      "comp": VERBAL[m.group(1)], "value": _num(m.group(2)), "note": False, "verbal": True})
    for kind, pat in TEST_RES.items():
        for m in pat.finditer(region):
            items.append({"kind": kind, "start": m.start(), "end": m.end(), "text": m.group(0),
                          "df": (m.group(1) or "").strip() or None, "value": _num(m.group(2))})
    for kind, pat in ES_RES.items():
        for m in pat.finditer(region):
            items.append({"kind": "es:" + kind, "start": m.start(), "end": m.end(), "text": m.group(0),
                          "value": _num(m.group(1))})
    return sorted(items, key=lambda x: (x["start"], x["kind"]))


def has_effect_size(region: str, test: dict, es: list[dict], window: int = 150) -> bool:
    """檢定之後 window 字內、且中間沒有句號的效果量（R2 不算）。PDF 的折行不可當成句界。"""
    for e in es:
        if e["kind"] != "es:R2" and 0 <= e["start"] - test["end"] <= window:
            if not SENT_END.search(region, test["end"], e["start"]):
                return True
    return False


def summarise(region: str, items: list[dict]) -> dict:
    ps = [i for i in items if i["kind"] == "p" and not i["note"]]
    exact = [i for i in ps if i["comp"] == "=" and i["value"] > 0]
    nonsig = [i for i in ps if (i["comp"] == "=" and i["value"] >= .05) or (i["comp"] in ">≥≧" and i["value"] >= .05)]
    tf = [i for i in items if i["kind"] in ("t", "F")]
    es = [i for i in items if i["kind"].startswith("es:")]
    n = Counter(i["kind"] for i in items)
    return {"n_p": len(ps), "n_p_exact": len(exact), "n_p_ineq": sum(i["comp"] != "=" for i in ps),
            "n_p_zero": sum(i["comp"] == "=" and i["value"] == 0 for i in ps), "n_p_nonsig": len(nonsig),
            "n_p_note": sum(i["kind"] == "p" and i["note"] for i in items), "n_p_verbal": sum(i["verbal"] for i in ps),
            "n_t": n["t"], "n_F": n["F"], "n_chi2": n["chi2"], "n_r": n["r"], "n_z": n["z"],
            "n_tF": len(tf), "n_tF_df": sum(bool(i["df"]) for i in tf),
            "n_tF_es": sum(has_effect_size(region, i, es) for i in tf), "n_es": len(es),
            "es_kinds": "|".join(sorted({i["kind"][3:] for i in es}))}


def region_of(text: str) -> tuple[str, bool]:
    """與 method_screen.extract_report 相同的範圍：方法段落起點到參考文獻。"""
    body = body_text(nfkc(text))
    return analysis_region(body, locate_method(body))


def process(path: str) -> tuple[dict, list[dict]]:
    p = Path(path)
    year, _, rid = p.stem.partition("_")
    row = {"file": p.name, "year": year, "id": rid, "version": VERSION, "error": ""}
    try:
        region, bounded = region_of(pdf_text(p)[0])
    except Exception as e:  # 壞檔或加密檔：記錄後繼續
        return {**row, "error": type(e).__name__}, []
    items = find_items(region)
    for i in items:
        i["context"] = region[max(0, i["start"] - PAD): i["end"] + PAD].replace("\n", " ")
    return {**row, "region_chars": len(region), "bounded": int(bounded), **summarise(region, items)}, items


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def cmd_extract(a) -> None:
    files = sorted(str(p) for p in Path(a.pdf_dir).glob("*.pdf"))
    if a.limit:
        files = files[: a.limit]
    if not files:
        sys.exit("找不到 PDF。")
    rows = []
    with (a.data / "symbol_items.jsonl").open("w", encoding="utf-8") as fh, ProcessPoolExecutor(a.workers) as ex:
        for k, (row, items) in enumerate(ex.map(process, files, chunksize=8), 1):
            rows.append(row)
            if items:
                fh.write(json.dumps({"file": row["file"], "items": items}, ensure_ascii=False) + "\n")
            if k % 500 == 0:
                print(f"{k}/{len(files)}", file=sys.stderr)
    write_csv(a.data / "symbol_extract.csv", rows, FIELDS)
    print(f"完成 {len(rows)} 份，讀取失敗 {sum(bool(r['error']) for r in rows)} 份。")


def pct(a: int, b: int) -> str:
    return f"{100 * a / b:.1f}%" if b else "—"


def summary_table(rows: list[dict]) -> list[str]:
    """只含彙總數字，不含檔名或原文。"""
    by = defaultdict(list)
    for r in rows:
        if not r["error"]:
            by[r["year"]].append({k: int(r[k] or 0) for k in FIELDS if k.startswith("n_")})
    out = ["| 年度 | 報告數 | 有符號式 p 值 | 有 t 或 F 檢定 | t、F 檢定數 | 其中有自由度 | 其中同句有效果量 | p 值數 | 其中為確切值 |",
           "|---|---|---|---|---|---|---|---|---|"]
    for y, rs in sorted(by.items()) + [("合計", [r for v in by.values() for r in v])]:
        s = lambda k: sum(r[k] for r in rs)  # noqa: E731
        out.append(f"| {y} | {len(rs)} | {pct(sum(r['n_p'] > 0 for r in rs), len(rs))} | "
                   f"{pct(sum(r['n_tF'] > 0 for r in rs), len(rs))} | {s('n_tF')} | {pct(s('n_tF_df'), s('n_tF'))} | "
                   f"{pct(s('n_tF_es'), s('n_tF'))} | {s('n_p')} | {pct(s('n_p_exact'), s('n_p'))} |")
    return out


def cmd_summary(a) -> None:
    rows = read_csv(a.data / "symbol_extract.csv")
    print(f"symbol_extract {VERSION}：{len(rows)} 份，讀取失敗 {sum(bool(r['error']) for r in rows)} 份。尚未經人工抽查。")
    print("\n".join(summary_table(rows)))


def excluded_ids(paths: list[Path]) -> set[str]:
    """只讀 id 欄，不顯示任何內容（保留樣本、試編與抽查的 key 檔不可打開檢視）。"""
    return {r["id"] for p in paths if p.exists() for r in read_csv(p) if r.get("id")}


def draw_audit(rows: list[dict], skip: set[str], n_hit: int, n_zero: int, seed: int = SEED) -> list[dict]:
    ok = sorted((r for r in rows if not r["error"] and r["id"] not in skip), key=lambda r: r["file"])
    n_items = lambda r: sum(int(r[k] or 0) for k in ("n_p", "n_tF", "n_chi2", "n_r", "n_z", "n_es"))  # noqa: E731
    hit, zero = [r for r in ok if n_items(r)], [r for r in ok if not n_items(r)]
    rng = random.Random(seed)
    pick = ([{**r, "stratum": "hit", "frame": len(hit)} for r in rng.sample(hit, min(n_hit, len(hit)))]
            + [{**r, "stratum": "zero", "frame": len(zero)} for r in rng.sample(zero, min(n_zero, len(zero)))])
    rng.shuffle(pick)
    return [{**r, "no": k} for k, r in enumerate(pick, 1)]


def cmd_audit(a) -> None:
    rows = read_csv(a.data / "symbol_extract.csv")
    pick = draw_audit(rows, excluded_ids([a.data / n for n in a.exclude]), a.n_hit, a.n_zero)
    wanted = {r["file"]: r for r in pick}
    rng, item_rows = random.Random(SEED), []
    with (a.data / "symbol_items.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            d = json.loads(line)
            if d["file"] in wanted:
                its = d["items"] if len(d["items"]) <= a.max_items else sorted(rng.sample(d["items"], a.max_items), key=lambda i: i["start"])
                item_rows += [{"no": wanted[d["file"]]["no"], "file": d["file"],
                               "kind": i["kind"] + ("(note)" if i.get("note") else ""), "text": i["text"],
                               "context": i["context"], "correct_1_0": ""} for i in its]
    item_rows.sort(key=lambda r: r["no"])
    write_csv(a.data / "symbol_audit_items.csv", item_rows, ["no", "file", "kind", "text", "context", "correct_1_0"])
    write_csv(a.data / "symbol_audit_reports.csv",
              [{**r, "missed_0_1_2": "", "image_table_1_0": "", "note": ""} for r in pick],
              ["no", "file", "missed_0_1_2", "image_table_1_0", "note"])
    write_csv(a.data / "symbol_audit_key.csv", pick, ["no", "file", "id", "stratum", "frame"])
    print(f"抽出 {len(pick)} 份（有擷取結果 {sum(r['stratum'] == 'hit' for r in pick)}、沒有 {sum(r['stratum'] == 'zero' for r in pick)}），"
          f"待核對的擷取項目 {len(item_rows)} 筆。")


def score(items: list[dict], reports: list[dict]) -> list[str]:
    done = [r for r in items if r["correct_1_0"].strip() in ("0", "1")]
    out = [f"擷取項目：已核對 {len(done)}／{len(items)} 筆，正確 {pct(sum(r['correct_1_0'].strip() == '1' for r in done), len(done))}。"]
    for kind in sorted({r["kind"].split(":")[0] for r in done}):
        ks = [r for r in done if r["kind"].split(":")[0] == kind]
        out.append(f"- {kind}：{sum(r['correct_1_0'].strip() == '1' for r in ks)}／{len(ks)} 正確")
    rd = [r for r in reports if r["missed_0_1_2"].strip() in ("0", "1", "2")]
    c = Counter(r["missed_0_1_2"].strip() for r in rd)
    out.append(f"報告：已判讀 {len(rd)}／{len(reports)} 份；沒有漏抓 {c['0']}、漏抓少數 {c['1']}、漏抓多數 {c['2']}；"
               f"統計結果在圖片表格 {sum(r['image_table_1_0'].strip() == '1' for r in rd)} 份。")
    return out


def cmd_score(a) -> None:
    print("\n".join(score(read_csv(a.data / "symbol_audit_items.csv"), read_csv(a.data / "symbol_audit_reports.csv"))))


# --------------------------------------------------------------------------- 抽查用 HTML
KIND_ZH = {"p": "p 值", "t": "t 檢定", "F": "F 檢定", "chi2": "卡方", "r": "相關係數 r", "z": "z 檢定"}
ES_ZH = {"d": "Cohen's d", "g": "Hedges' g", "eta2": "η²", "omega2": "ω²", "R2": "R²", "effect_zh": "效果量"}
CSS = """
body{font-family:"Noto Sans TC","Microsoft JhengHei",sans-serif;line-height:1.75;margin:0;color:#1a1a1a;background:#fff}
header{position:sticky;top:0;background:#f6f6f6;border-bottom:1px solid #bbb;padding:.5em 1em;font-size:.9em;z-index:2}
header a,header button{margin-right:.8em} main{padding:1em 1.5em;max-width:60em}
.txt{white-space:pre-wrap;word-break:break-word} .out{color:#8a8a8a;background:#fafafa}
.sep{margin:1em 0;padding:.3em .6em;background:#333;color:#fff;font-size:.85em}
mark{padding:0 .15em;border-radius:3px;color:#000} mark.p{background:#ffe066} mark.test{background:#9ad1ff}
mark.es{background:#b4e8a8} mark.note{background:#e2e2e2} mark .df{background:#ffb3d1;border-radius:2px}
mark.insample{outline:2px solid #c00} mark.outside{background:none;border:1px dashed #999;color:#666}
mark.cur{box-shadow:0 0 0 4px #ff7a00} sup.n{font-size:.7em;color:#c00;font-weight:bold;margin-left:1px}
table{border-collapse:collapse} td,th{border:1px solid #bbb;padding:.25em .6em;text-align:right} td.l,th.l{text-align:left}
.warn{color:#b00020}
"""
JS = """
let k=-1;const ms=[...document.querySelectorAll('main mark')];
function go(d){if(!ms.length)return;if(k>=0)ms[k].classList.remove('cur');k=(k+d+ms.length)%ms.length;
ms[k].classList.add('cur');ms[k].scrollIntoView({block:'center'});}
"""
LEGEND = ('<mark class="p">p 值</mark> <mark class="test">t／F／χ²／r／z<span class="df">(自由度)</span></mark> '
          '<mark class="es">效果量</mark> <mark class="note">表格附註的 p</mark> '
          '<mark class="p insample">紅框＝列在抽查表</mark><sup class="n">列號</sup> '
          '<mark class="outside">虛線＝範圍外、程式沒有計入</mark>')


def kind_label(i: dict) -> str:
    if i["kind"].startswith("es:"):
        return "效果量 " + ES_ZH.get(i["kind"][3:], i["kind"][3:])
    return KIND_ZH.get(i["kind"], i["kind"]) + ("（表格附註，不計入）" if i.get("note") else "")


def region_parts(text: str) -> tuple[str, str, str, bool]:
    """回傳 (範圍前, 擷取範圍, 範圍後, 是否起訖標題都找到)。擷取範圍與 region_of() 完全相同；
    若與 method_screen 的切法對不上（規則日後改動），前後段回傳空字串，只顯示擷取範圍。"""
    full = nfkc(text)
    body = body_text(full)
    loc = locate_method(body)
    region, bounded = analysis_region(body, loc)
    try:
        if loc:
            start, after = loc["start"], loc["end"]
        else:
            r = ms._find_heading(ms.RESULT_HEAD, body, 0, skip_toc=True)
            start = after = r.start() if r else 0
        ref = ms._find_heading(ms.REF_HEAD, body, after, skip_toc=True)
        end = ref.start() if ref else len(body)
        if ms.squash(body[start:end]) != region:
            raise ValueError
        return ms.squash(full[: len(full) - len(body) + start]), region, ms.squash(body[end:]), bounded
    except Exception:
        return "", region, "", bounded


def mark_text(text: str, items: list[dict], outside: bool = False) -> str:
    """把 items 的位置包成 <mark>。重疊的項目併入前一個標記的說明文字。"""
    out, pos, last = [], 0, None
    for i in items:
        tip = kind_label(i) + ("｜範圍外，程式沒有計入" if outside else
                               f"｜抽查表第 {i['row']} 列" if i.get("row") else "｜未列入抽查表")
        if i["start"] < pos:
            if last is not None:
                out[last] = out[last].replace('title="', f'title="（重疊：{html.escape(tip, quote=True)}）', 1)
            continue
        out.append(html.escape(text[pos: i["start"]]))
        cls = "note" if i.get("note") else "p" if i["kind"] == "p" else "es" if i["kind"].startswith("es:") else "test"
        cls += " outside" if outside else " insample" if i.get("row") else ""
        seg, df = text[i["start"]: i["end"]], i.get("df")
        if df and df in seg:
            a = seg.index(df)
            inner = f'{html.escape(seg[:a])}<span class="df">{html.escape(df)}</span>{html.escape(seg[a + len(df):])}'
        else:
            inner = html.escape(seg)
        sup = f'<sup class="n">{i["row"]}</sup>' if i.get("row") and not outside else ""
        last = len(out)
        out.append(f'<mark class="{cls}" title="{html.escape(tip, quote=True)}">{inner}</mark>{sup}')
        pos = i["end"]
    out.append(html.escape(text[pos:]))
    return "".join(out)


def assign_rows(items: list[dict], audit_rows: list[dict]) -> int:
    """把抽查表的列號（Excel 列號，含標題列）對回擷取項目；回傳對不上的列數。"""
    pool = defaultdict(list)
    for i in items:
        ctx = i.get("context", "")
        pool[(i["text"], ctx)].append(i)
    lost = 0
    for r in audit_rows:
        cand = [i for i in pool[(r["text"], r["context"])] if "row" not in i]
        if not cand:  # 試算表軟體存檔後前後文可能被改動：退而只比對擷取文字，依出現順序
            cand = [i for i in items if "row" not in i and i["text"].strip() == r["text"].strip()]
        if cand:
            cand[0]["row"] = r["row"]
        else:
            lost += 1
    return lost


def page(title: str, head: str, body: str) -> str:
    return (f'<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="robots" content="noindex">'
            f'<title>{html.escape(title)}</title><style>{CSS}</style><header>{head}</header><main>{body}</main>'
            f'<script>{JS}</script></html>')


def report_page(rep: dict, pdf_dir: Path, audit_rows: list[dict], nav: str) -> tuple[str, dict]:
    before, region, after, bounded = region_parts(pdf_text(pdf_dir / rep["file"])[0])
    items = find_items(region)
    for i in items:
        i["context"] = region[max(0, i["start"] - PAD): i["end"] + PAD].replace("\n", " ")
    lost = assign_rows(items, audit_rows)
    out_items = find_items(before), find_items(after)
    info = {"n_items": len(items), "n_sampled": len(audit_rows), "n_outside": sum(map(len, out_items)),
            "bounded": bounded, "lost": lost, "chars": len(region)}
    head = (f'<b>第 {rep["no"]} 份</b>　{nav}<button onclick="go(-1)">上一個標記</button>'
            f'<button onclick="go(1)">下一個標記</button><br>{LEGEND}')
    warn = "" if bounded else '<p class="warn">這份報告沒有同時找到方法段落起點與參考文獻標題，擷取範圍可能切錯，請特別留意淡色部分。</p>'
    if lost:
        warn += f'<p class="warn">抽查表有 {lost} 列在本頁對不到位置（PDF 與抽查時不同？），請回報。</p>'
    body = (f'<p>檔名 {html.escape(rep["file"])}。擷取範圍 {len(region):,} 字，擷取 {len(items)} 筆，其中 {len(audit_rows)} 筆列在抽查表；'
            f'範圍外另有 {info["n_outside"]} 筆符合規則但沒有計入。判讀結果請填在 symbol_audit_reports.csv 的第 {rep["no"]} 份。</p>{warn}'
            + (f'<div class="sep">擷取範圍之前（程式沒有讀）</div><div class="txt out">{mark_text(before, out_items[0], True)}</div>' if before else "")
            + f'<div class="sep">擷取範圍開始（方法段落起點）</div><div class="txt">{mark_text(region, items)}</div>'
            + '<div class="sep">擷取範圍結束</div>'
            + (f'<div class="txt out">{mark_text(after, out_items[1], True)}</div>' if after else ""))
    return page(f'抽查 {rep["no"]}', head, body), info


def is_git_ignored(path: Path) -> bool | None:
    """True＝已被忽略；False＝在 repo 內但沒有被忽略；None＝無法判斷（沒有 git 或不在 repo 內）。"""
    try:
        r = subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", str(path)], capture_output=True)
    except OSError:
        return None
    return {0: True, 1: False}.get(r.returncode)


def cmd_audit_html(a) -> None:
    out = a.out.resolve()
    if is_git_ignored(out / "index.html") is False:
        sys.exit(f"輸出資料夾沒有被 .gitignore 排除，頁面含報告全文，不能放在這裡：{out}")
    reports = read_csv(a.data / "symbol_audit_reports.csv")   # 只讀取，不改寫已填的內容
    by_file = defaultdict(list)
    for k, r in enumerate(read_csv(a.data / "symbol_audit_items.csv"), 2):  # Excel 列號：標題列是第 1 列
        by_file[r["file"]].append({**r, "row": k})
    out.mkdir(parents=True, exist_ok=True)
    rows, missing = [], 0
    for n, rep in enumerate(reports):
        name = f'{int(rep["no"]):02d}.html'
        prev = f'<a href="{int(reports[n - 1]["no"]):02d}.html">← 上一份</a>' if n else ""
        nxt = f'<a href="{int(reports[n + 1]["no"]):02d}.html">下一份 →</a>' if n + 1 < len(reports) else ""
        try:
            doc, info = report_page(rep, Path(a.pdf_dir), by_file[rep["file"]], f'<a href="index.html">總表</a>{prev}{nxt}')
        except Exception as e:
            missing += 1
            doc, info = page(f'抽查 {rep["no"]}', f'<b>第 {rep["no"]} 份</b>　<a href="index.html">總表</a>',
                             f'<p class="warn">讀不到 PDF（{type(e).__name__}）。</p>'), None
        (out / name).write_text(doc, encoding="utf-8")
        done = rep.get("missed_0_1_2", "").strip()
        rows.append(f'<tr><td><a href="{name}">{rep["no"]}</a></td>'
                    + (f'<td>{info["n_items"]}</td><td>{info["n_sampled"]}</td><td>{info["n_outside"]}</td>'
                       f'<td>{info["chars"]:,}</td><td class="l">{"" if info["bounded"] else "起訖標題不完整"}'
                       f'{"；有列對不到" if info["lost"] else ""}</td>' if info else '<td colspan="5" class="l warn">讀不到 PDF</td>')
                    + f'<td class="l">{"已填 " + html.escape(done) if done else "未填"}</td></tr>')
    index = ('<p>每一頁是程式實際讀取的文字，擷取到的統計量已標色；淡色是程式沒有讀的部分。'
             '請對照頁面判斷有沒有漏抓，結果填在 symbol_audit_reports.csv（本程式不會改動兩張抽查表）。'
             '這些頁面含報告全文，只能留在這台電腦。</p>'
             '<table><tr><th>編號</th><th>擷取筆數</th><th>列在抽查表</th><th>範圍外符合規則</th><th>範圍字數</th>'
             '<th class="l">提醒</th><th class="l">漏抓判讀（產生頁面時）</th></tr>' + "".join(rows) + "</table>")
    (out / "index.html").write_text(page("符號式擷取抽查", f"<b>符號式擷取抽查</b>　{LEGEND}", index), encoding="utf-8")
    print(f"已產生 {len(reports)} 頁與 index.html，讀不到 PDF {missing} 份。輸出在已被 git 忽略的資料夾；不要提交、同步或貼出。")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, default=DATA)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("extract")
    e.add_argument("pdf_dir")
    e.add_argument("--workers", type=int, default=4)
    e.add_argument("--limit", type=int, default=0)
    e.set_defaults(fn=cmd_extract)
    sub.add_parser("summary").set_defaults(fn=cmd_summary)
    au = sub.add_parser("audit")
    au.add_argument("--n-hit", type=int, default=40)
    au.add_argument("--n-zero", type=int, default=10)
    au.add_argument("--max-items", type=int, default=8)
    au.add_argument("--exclude", nargs="*", default=["holdout_key.csv", "pilot_key.csv", "audit_key.csv"])
    au.set_defaults(fn=cmd_audit)
    sub.add_parser("score").set_defaults(fn=cmd_score)
    ah = sub.add_parser("audit-html")
    ah.add_argument("pdf_dir")
    ah.add_argument("--out", type=Path, default=ROOT / "private_out" / "symbol_audit_html")
    ah.set_defaults(fn=cmd_audit_html)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
