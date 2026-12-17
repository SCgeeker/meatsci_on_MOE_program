#!/usr/bin/env python3
"""
保留樣本：估計 method_screen 篩選規則的漏判與誤判。規則凍結（commit）後才執行。

步驟（輸出都在 data/，不進 git）：
  1. 抽候選池：107–114 年度每年 30 份已公開報告，排除修規則時看過的報告
       uv run python analysis/holdout_sample.py pool
  2. 用凍結版規則篩選候選池（四類 PDF 都要留）
       uv run python scraper/tpr_site.py abstracts --channel msedge --records data/holdout_pool.jsonl \\
         --out data/holdout_screen.jsonl --pdf-dir data/pdfs_holdout --keep inferential,descriptive,qualitative,unclear
  3. 抽 60 份：非推論統計 40 份、推論統計 20 份
       uv run python analysis/holdout_sample.py draw

draw 產生兩個檔案：
  data/holdout_blind.csv  給判讀者填寫，不含程式標籤
  data/holdout_key.csv    標籤與抽樣權重；判讀完成前不要打開，也不要交給判讀者

非推論統計層多抽，是為了估計漏判率；推算整體比率時必須用 weight 加權。
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

from method_screen import EXTRACT_VERSION

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SEED = 20261218          # 與格式試抓的 20261217 不同；凍結後不可更改
AS_OF = date(2026, 12, 17)  # 以此日判斷是否已公開，避免執行日不同而抽出不同樣本
YEARS = range(107, 115)


def read_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def seen_ids(data: Path = DATA) -> set[str]:
    """修訂規則時看過的報告：各次試跑的輸出，以及已下載的 PDF。"""
    files = [data / n for n in ("abstracts.jsonl", "screen.jsonl", "format_pilot_records.jsonl")]
    missing = [f.name for f in files if not f.exists()]
    if missing:
        sys.exit(f"缺少試跑紀錄 {missing}，無法排除看過的報告。")
    ids = {r["id"] for f in files for r in read_jsonl(f)}
    return ids | {p.stem.split("_", 1)[1] for d in ("pdfs", "pdfs_format_pilot") for p in (data / d).glob("*_*.pdf")}


def is_public(r: dict, as_of: date) -> bool:
    try:
        return date(*map(int, r["publishDate"].split("/"))) <= as_of
    except (AttributeError, TypeError, ValueError):
        return False


def draw_pool(recs: list[dict], seen: set[str], per_year: int, seed: int, as_of: date) -> list[dict]:
    by_year = defaultdict(dict)
    for r in recs:
        if r["id"] not in seen and is_public(r, as_of):
            by_year[r["projectYear"]][r["id"]] = r
    rng, out = random.Random(seed), []
    for y in sorted(by_year):
        ids = sorted(by_year[y])
        if len(ids) < per_year:
            sys.exit(f"{y} 年度只有 {len(ids)} 份可抽，少於 {per_year}。")
        out += [by_year[y][i] for i in rng.sample(ids, per_year)]
    return out


def draw_sample(rows: list[dict], n_other: int, n_inferential: int, seed: int, version: str) -> list[dict]:
    rows = [r for r in rows if not r.get("error")]
    if wrong := {str(r.get("extract_version")) for r in rows} - {version}:
        sys.exit(f"篩選結果含其他規則版本 {sorted(wrong)}，應全部為 {version}。")
    strata = {"other": [], "inferential": []}
    for r in rows:
        strata["inferential" if r["method_label"] == "inferential" else "other"].append(r)
    rng, out = random.Random(seed), []
    for name, n in (("other", n_other), ("inferential", n_inferential)):
        pool = sorted(strata[name], key=lambda r: r["id"])
        if len(pool) < n:
            sys.exit(f"{name} 層只有 {len(pool)} 份，少於 {n}；請擴大候選池。")
        out += [{**r, "stratum": name, "weight": len(pool) / n} for r in rng.sample(pool, n)]
    rng.shuffle(out)  # 順序不可透露層別
    return out


def blind_rows(sample: list[dict]) -> list[dict]:
    return [{"no": k, "pdf": f"{r['projectYear']}_{r['id']}.pdf", "has_inferential": "", "evidence_page": "", "note": ""}
            for k, r in enumerate(sample, 1)]


def write_csv(p: Path, rows: list[dict]) -> None:
    if p.exists():
        sys.exit(f"{p} 已存在；為避免覆寫判讀結果，請先移走。")
    with p.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main():
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("pool", help="抽候選池")
    s.add_argument("--per-year", type=int, default=30)
    s = sub.add_parser("draw", help="依篩選結果抽保留樣本，輸出盲評表與對照檔")
    s.add_argument("--n-other", type=int, default=40)
    s.add_argument("--n-inferential", type=int, default=20)
    a = ap.parse_args()
    if a.cmd == "pool":
        out = DATA / "holdout_pool.jsonl"
        if out.exists():
            sys.exit(f"{out} 已存在，不重抽。")
        recs = [r for r in read_jsonl(DATA / "records.jsonl") if r["projectYear"] in YEARS]
        seen = seen_ids()
        pool = draw_pool(recs, seen, a.per_year, SEED, AS_OF)
        out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in pool), encoding="utf-8")
        print(f"排除看過的 {len(seen)} 份；候選池 {len(pool)} 份 → {out}")
    else:
        pool, rows = read_jsonl(DATA / "holdout_pool.jsonl"), read_jsonl(DATA / "holdout_screen.jsonl")
        ok = {r["id"] for r in rows if not r.get("error")}
        if lost := [r["id"] for r in pool if r["id"] not in ok]:
            print(f"注意：候選池有 {len(lost)} 份沒有篩選結果（未處理或下載失敗），不在抽樣範圍：{lost}")
        sample = draw_sample(rows, a.n_other, a.n_inferential, SEED, EXTRACT_VERSION)
        write_csv(DATA / "holdout_blind.csv", blind_rows(sample))
        keys = ("id", "projectYear", "stratum", "weight", "method_label", "inferential_basis", "method_suspect", "extract_version")
        write_csv(DATA / "holdout_key.csv", [{"no": k, **{c: r.get(c) for c in keys}} for k, r in enumerate(sample, 1)])
        print(f"保留樣本 {len(sample)} 份 → data/holdout_blind.csv（判讀用）、data/holdout_key.csv（判讀完成前勿開）")


if __name__ == "__main__":
    main()
