#!/usr/bin/env python3
"""
全量資料核對與方法分布（不需人工編碼）。只在 office 執行：讀含姓名的逐筆結果，只輸出分組數字。

  uv run python analysis/corpus_tables.py --sheet 原始盲評=data/<原始判讀表>.csv --sheet 更正後=data/holdout_blind.csv

輸出：
  data/analysis_v011.csv      去姓名分析表（不進 git；仍含報告 id，不可外傳）
  docs/method_distribution.md 整體與分組數字（可進 git）

作法（看到分組結果前訂定）：
  - 同一 id 有多筆時取最後一筆成功紀錄；清單中的每一筆都要歸入一種狀態。
  - 有推論統計的比例 = [I(1−誤判率) + O×漏判率] / (I+O)，I、O 為該組程式判推論／非推論統計的份數。
  - 誤判率、漏判率用保留樣本加權估計；區間由 Beta(p·n_eff+1, (1−p)·n_eff+1) 抽樣，n_eff 為 Kish 有效樣本數。
    第一個 --sheet 為主要結果；排除「無法判斷」。
  - 各組套用相同錯誤率。另列「抵銷誤判率」：該組誤判率要到多少，校正後比例才會等於整體。
  - 少於 MIN_CELL 份的組合併；合併後仍不足則不列比例。
  - 學校類型例外（2026-12-29 PI 決定，看過分組結果後）：不合併；少於 MIN_CELL 份或少於 FEW_SCHOOLS 所學校的類型，
    只列校名，不列份數與比例。
  - design_guess 未經驗證，只列字眼出現的次數。R1–R7 旗標不在此輸出（等 OSF 登錄）。
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import holdout_score as hs  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
LABELS = ("inferential", "descriptive", "qualitative", "unclear")
MIN_CELL, SEED, REPS = 10, 20261229, 20_000
FEW_SCHOOLS = 3
MERGED = "其他（少於 10 份的組合併）"


def read_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").split("\n") if l.strip()]


def pub_date(r: dict) -> date | None:
    try:
        return date(*map(int, r["publishDate"].split("/")))
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


def latest(rows: list[dict]) -> dict[str, dict]:
    """每個 id 取最後一筆成功紀錄；沒有成功過才留失敗紀錄。"""
    out: dict[str, dict] = {}
    for r in rows:
        if not r.get("error") or out.get(r["id"], {"error": 1}).get("error"):
            out[r["id"]] = r
    return out


def reconcile(recs: list[dict], screen: dict[str, dict], as_of: date) -> tuple[Counter, dict[str, list[str]]]:
    """清單逐筆歸類。回傳各狀態筆數，以及需要追查的 id（只印在本機畫面）。"""
    tally, odd, seen = Counter(), defaultdict(list), set()
    for r in recs:
        i, d = r["id"], pub_date(r)
        if i in seen:
            s = "清單重複的 id"
        elif i in screen:
            s = "失敗" if screen[i].get("error") else "成功"
        elif d is None:
            s = "沒有可用的公開日"
        else:
            s = "公開日未到" if d > as_of else "已公開但沒有篩選紀錄"
        seen.add(i)
        tally[s] += 1
        if s not in ("成功", "公開日未到"):
            odd[s].append(i)
    if extra := sorted(set(screen) - seen):
        tally["有篩選紀錄但不在清單"] = len(extra)
        odd["有篩選紀錄但不在清單"] = extra
    return tally, odd


def template_version(year: int, total_year: int) -> str:
    """範本版本依年度與期程（編碼本 v0.2 草案）：113 年度多年期也用 114 年度版本。"""
    if year >= 114 or (year == 113 and total_year > 1):
        return "y114"
    return "y107" if year == 107 else "y108_110" if year <= 110 else "y111_113"


def discipline(name: str | None) -> str:
    """網站細類（例如「通識(含體育)-體育課程」）取「-」前的學門；早期年度沒有細類。"""
    return (name or "").split("-")[0].strip() or "未填"


def analysis_rows(screen: dict[str, dict]) -> list[dict]:
    pi, school, out = {}, {}, []
    for i in sorted(screen):
        r = screen[i]
        if r.get("error"):
            continue
        y, t = int(r["projectYear"]), int(r.get("totalYear") or 1)
        out.append({
            "id": i, "year": y, "discipline": discipline(r.get("domainName")), "school_type": r.get("schoolType") or "未填",
            "project_duration": "multi_year" if t > 1 else "one_year", "template_version": template_version(y, t),
            # 群集代號：同一主持人或學校給同一個流水號，不含姓名
            "pi_key": pi.setdefault((r.get("teacherName"), r.get("schoolName")), len(pi) + 1),
            "school_key": school.setdefault(r.get("schoolName"), len(school) + 1),
            **{k: r.get(k) for k in ("method_label", "inferential_basis", "has_qual", "design_guess", "screen_source",
                                     "method_suspect", "likely_scanned", "n_pages", "submit_date", "sha256", "fetched_at")}})
    return out


def error_rates(rows: list[dict]) -> dict[str, tuple[float, float, int]]:
    """每層的（加權錯誤率, Kish 有效樣本數, 份數）。"""
    out = {}
    for s in hs.STRATA:
        d = hs.decided([r for r in rows if r["stratum"] == s], "exclude")
        w = sum(x[2] for x in d)
        out[s] = (sum(x[2] for x in d if x[0] != x[1]) / w, w * w / sum(x[2] ** 2 for x in d), len(d))
    return out


def draw_errors(e: dict, reps: int = REPS, seed: int = SEED) -> list[tuple[float, float]]:
    rng = random.Random(seed)

    def b(s):
        p, n, _ = e[s]
        return rng.betavariate(p * n + 1, (1 - p) * n + 1)
    return [(b("inferential"), b("other")) for _ in range(reps)]


def corrected(i: int, o: int, fp: float, fn: float) -> float:
    return (i * (1 - fp) + o * fn) / (i + o)


def interval(i: int, o: int, draws: list[tuple[float, float]]) -> tuple[float, float]:
    v = sorted(corrected(i, o, *d) for d in draws)
    return v[int(0.025 * len(v))], v[int(0.975 * len(v))]


def tipping_fp(i: int, o: int, fn: float, target: float) -> float | None:
    """只改該組誤判率，使校正後比例等於 target；做不到（不在 0–1）回傳 None。"""
    fp = 1 - (target * (i + o) - o * fn) / i if i else -1
    return fp if 0 <= fp <= 1 else None


def school_names(screen: dict[str, dict]) -> dict[str, list[str]]:
    """學校類型 → 校名（已排序）；只供學校很少的類型列出校名。"""
    out = defaultdict(set)
    for r in screen.values():
        if not r.get("error"):
            out[r.get("schoolType") or "未填"].add(r.get("schoolName") or "未填")
    return {k: sorted(v) for k, v in out.items()}


def group(rows: list[dict], key: str, merge: bool = True) -> list[tuple[str, list[dict]]]:
    by = defaultdict(list)
    for r in rows:
        by[str(r[key])].append(r)
    if not merge:
        return sorted(by.items())
    big = sorted((k, v) for k, v in by.items() if len(v) >= MIN_CELL)
    rest = [r for v in by.values() if len(v) < MIN_CELL for r in v]
    return big + ([(MERGED, rest)] if rest else [])


def pct(x: float) -> str:
    return f"{x:.1%}"


def report(rows, tally, sheets, as_of, schools: dict[str, list[str]] | None = None) -> str:
    n = len(rows)
    I = sum(r["method_label"] == "inferential" for r in rows)
    L = ["# 方法分布（規則 0.1.1，全部已公開報告）", "",
         "由 `analysis/corpus_tables.py` 產生，只含整體與分組數字。作法見程式檔頭。程式標籤不是編碼結果。", "",
         "## 清單核對", "", f"公開與否以 {as_of} 判斷。", "", "| 狀態 | 筆數 |", "|---|---|"]
    L += [f"| {k} | {v:,} |" for k, v in tally.most_common()]
    L += ["", "## 有推論統計的比例（整體）", "", f"程式標籤：{I:,}/{n:,} = {pct(I / n)}。", "",
          "| 判讀表 | 誤判率（加權） | 漏判率（加權） | 校正後比例 | 95% 區間 |", "|---|---|---|---|---|"]
    est = {}
    for name, e in sheets.items():
        fp, fn = e["inferential"][0], e["other"][0]
        est[name] = (fp, fn, draw_errors(e))
        lo, hi = interval(I, n - I, est[name][2])
        L.append(f"| {name} | {pct(fp)}（n = {e['inferential'][2]}） | {pct(fn)}（n = {e['other'][2]}） "
                 f"| {pct(corrected(I, n - I, fp, fn))} | {pct(lo)}–{pct(hi)} |")
    main = next(iter(est))
    fp, fn, draws = est[main]
    overall = corrected(I, n - I, fp, fn)
    L += ["", f"以下分組表用「{main}」校正，並假設各組錯誤率相同。各組區間共用同一組錯誤率，不可用區間是否重疊來判斷組間差異。",
          "「抵銷誤判率」是該組誤判率要到多少，校正後比例才會等於整體；「—」表示只改誤判率無法抵銷。"]
    for key, title in (("year", "年度"), ("discipline", "學門"), ("school_type", "學校類型"), ("template_version", "範本版本")):
        L += ["", f"## 依{title}", "", f"| {title} | 份數 | " + " | ".join(LABELS) + " | 校正後推論統計 | 95% 區間 | 抵銷誤判率 |",
              "|" + "---|" * (len(LABELS) + 5)]
        by_school = key == "school_type" and schools is not None
        if by_school:
            L.insert(-2, f"份數少於 {MIN_CELL} 或學校少於 {FEW_SCHOOLS} 所的類型只列校名，不列份數與比例。\n")
        for k, g in group(rows, key, merge=not by_school):
            if by_school and (len(g) < MIN_CELL or len(schools.get(k, [])) < FEW_SCHOOLS):
                L.append(f"| {k} | {', '.join(schools.get(k, []))} |" + " |" * (len(LABELS) + 3))
                continue
            if len(g) < MIN_CELL:
                L.append(f"| {k} | 少於 {MIN_CELL} |" + " |" * (len(LABELS) + 3))
                continue
            c = Counter(r["method_label"] for r in g)
            i, o = c["inferential"], len(g) - c["inferential"]
            lo, hi = interval(i, o, draws)
            t = tipping_fp(i, o, fn, overall)
            L.append(f"| {k} | {len(g):,} | " + " | ".join(pct(c[x] / len(g)) for x in LABELS)
                     + f" | {pct(corrected(i, o, fp, fn))} | {pct(lo)}–{pct(hi)} | {'—' if t is None else pct(t)} |")
    L += ["", "## 判斷依據與擷取品質（依年度）", "",
          "若某年度的判斷依據或擷取品質明顯不同，該年度的錯誤率可能也不同。「只靠弱線索」指只寫「顯著差異」之類而沒有寫明檢定。", "",
          "| 年度 | 份數 | 推論統計中只靠弱線索 | `method_suspect` | `likely_scanned` |", "|---|---|---|---|---|"]
    for k, g in group(rows, "year"):
        inf = [r for r in g if r["method_label"] == "inferential"]
        weak = sum((r["inferential_basis"] or "") == "body_weak" for r in inf)
        L.append(f"| {k} | {len(g):,} | {pct(weak / len(inf)) if inf else '—'} | {pct(sum(bool(r['method_suspect']) for r in g) / len(g))} "
                 f"| {pct(sum(bool(r['likely_scanned']) for r in g) / len(g))} |")
    L += ["", "## 設計字眼初判（未經驗證）", "", "`design_guess` 只代表報告出現該類字眼，不是設計類型的編碼結果。", "",
          "| 字眼類別 | 全部 | 程式判推論統計 |", "|---|---|---|"]
    for k, g in group([{**r, "design_guess": r["design_guess"] or "無"} for r in rows], "design_guess"):
        L.append(f"| {k} | {pct(len(g) / n)} | {pct(sum(r['method_label'] == 'inferential' for r in g) / max(I, 1))} |")
    return "\n".join(L) + "\n"


def load_sheet(sheet: Path, key: Path) -> list[dict]:
    a, b = (list(csv.DictReader(p.open(newline="", encoding="utf-8-sig"))) for p in (sheet, key))
    return hs.merge(a, b)


def main():
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--records", type=Path, default=ROOT / "data/records.jsonl")
    ap.add_argument("--screen", type=Path, default=ROOT / "data/screen_v011.jsonl")
    ap.add_argument("--key", type=Path, default=ROOT / "data/holdout_key.csv")
    ap.add_argument("--sheet", action="append", required=True, metavar="名稱=路徑", help="判讀表；第一個為主要結果")
    ap.add_argument("--as-of", type=date.fromisoformat, default=date(2026, 12, 28), help="下載時判斷公開與否的日期")
    ap.add_argument("--table", type=Path, default=ROOT / "data/analysis_v011.csv")
    ap.add_argument("--out", type=Path, default=ROOT / "docs/method_distribution.md")
    a = ap.parse_args()

    screen = latest(read_jsonl(a.screen))
    tally, odd = reconcile(read_jsonl(a.records), screen, a.as_of)
    rows = analysis_rows(screen)
    if bad := {r["method_label"] for r in rows} - set(LABELS):
        sys.exit(f"未知的標籤 {bad}")
    sheets = {n: error_rates(load_sheet(Path(p), a.key)) for n, p in (s.split("=", 1) for s in a.sheet)}
    with a.table.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    a.out.write_text(report(rows, tally, sheets, a.as_of, school_names(screen)), encoding="utf-8")
    print(dict(tally))
    for k, ids in odd.items():
        print(f"待追查（只在本機看）{k}：{ids[:20]}")
    print(f"{len(rows)} 份 → {a.table}、{a.out}")


if __name__ == "__main__":
    main()
