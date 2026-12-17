#!/usr/bin/env python3
"""
保留樣本計分：以人工判讀為準，估計 method_screen 0.1.1 篩選規則的漏判與誤判。

  uv run python analysis/holdout_score.py        # 判讀全部完成後才執行；會讀標籤對照檔

以下作法在打開標籤對照檔之前訂定並 commit：
  - 人工判為「有」即為陽性，「寫明」與「只說顯著」都算；程式標籤 inferential 為陽性，其餘為陰性。
  - 主要分析排除「無法判斷」；敏感度分析把它們全算「有」、全算「沒有」各做一次。
  - 分層錯誤率不加權，附 Wilson 95% 區間：other 層判為「有」的比例（程式說沒有而實際有）、
    inferential 層判為「沒有」的比例（程式說有而實際沒有）。
  - 整體的敏感度（1 − 漏判率）、特異度（1 − 誤判率）與推論統計比例用 weight 加權，
    區間用分層 bootstrap 百分位法（層內重抽）。
  - 只輸出整體與分層數字，不輸出個別報告。
"""
from __future__ import annotations

import csv
import math
import random
import sys
from collections import Counter
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
STRATA = ("other", "inferential")
MODES = {"exclude": "排除無法判斷（主要分析）", "yes": "無法判斷全算「有」", "no": "無法判斷全算「沒有」"}
NAMES = {"sensitivity": "敏感度", "specificity": "特異度", "prevalence_human": "推論統計比例（人工）",
         "prevalence_program": "推論統計比例（程式）"}
SEED, REPS = 20261219, 10_000


def complete(r: dict) -> bool:
    h = r["has_inferential"]
    return (h == "沒有" or (h in ("有", "無法判斷") and bool(r["evidence_page"].strip()))) and (
        h != "有" or r["test_named"] in ("寫明", "只說顯著"))


def merge(sheet: list[dict], key: list[dict]) -> list[dict]:
    if bad := [r["no"] for r in sheet if not complete(r)]:
        sys.exit(f"判讀表未填完：{bad}")
    k = {r["no"]: r for r in key}
    if len(k) != len(key) or len(sheet) != len(key) or {r["no"] for r in sheet} != set(k):
        sys.exit("判讀表與對照檔的編號不一致。")
    return [{"no": r["no"], "human": r["has_inferential"], "named": r["test_named"],
             "stratum": k[r["no"]]["stratum"], "weight": float(k[r["no"]]["weight"])} for r in sheet]


def decided(rows: list[dict], mode: str) -> list[tuple[bool, bool, float]]:
    """回傳（人工陽性, 程式陽性, 權重）。"""
    return [(r["human"] == "有" or (r["human"] == "無法判斷" and mode == "yes"), r["stratum"] == "inferential", r["weight"])
            for r in rows if r["human"] != "無法判斷" or mode != "exclude"]


def estimate(rows: list[dict], mode: str) -> dict[str, float]:
    d = decided(rows, mode)

    def rate(num, den):
        b = sum(w for h, p, w in d if den(h, p))
        return sum(w for h, p, w in d if den(h, p) and num(h, p)) / b if b else math.nan
    return {"sensitivity": rate(lambda h, p: p, lambda h, p: h), "specificity": rate(lambda h, p: not p, lambda h, p: not h),
            "prevalence_human": rate(lambda h, p: h, lambda h, p: True),
            "prevalence_program": rate(lambda h, p: p, lambda h, p: True)}


def wilson(x: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    p, d = x / n, 1 + z * z / n
    c, h = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def stratum_errors(rows: list[dict], mode: str) -> dict[str, tuple[int, int, tuple[float, float]]]:
    out = {}
    for s in STRATA:
        d = [h != p for h, p, _ in decided([r for r in rows if r["stratum"] == s], mode)]
        out[s] = (sum(d), len(d), wilson(sum(d), len(d)))
    return out


def bootstrap(rows: list[dict], mode: str, reps: int = REPS, seed: int = SEED) -> dict[str, tuple[float, float]]:
    rng, by = random.Random(seed), [[r for r in rows if r["stratum"] == s] for s in STRATA]
    draws = [estimate([r for g in by for r in rng.choices(g, k=len(g))], mode) for _ in range(reps)]
    out = {}
    for k in NAMES:
        v = sorted(x[k] for x in draws if not math.isnan(x[k]))
        out[k] = (v[int(0.025 * len(v))], v[min(int(0.975 * len(v)), len(v) - 1)])
    return out


def main():
    sys.stdout.reconfigure(errors="replace")
    sheet, key = (list(csv.DictReader((DATA / f).open(newline="", encoding="utf-8-sig")))
                  for f in ("holdout_blind.csv", "holdout_key.csv"))
    rows = merge(sheet, key)
    print("## 人工判讀 × 程式分層（份數，未加權）\n\n| 程式分層 | 人工判讀 | 檢定寫法 | 份數 |\n|---|---|---|---|")
    for (s, h, n), c in sorted(Counter((r["stratum"], r["human"], r["named"]) for r in rows).items()):
        print(f"| {s} | {h} | {n} | {c} |")
    for mode, title in MODES.items():
        e, est, ci = stratum_errors(rows, mode), estimate(rows, mode), bootstrap(rows, mode)
        print(f"\n## {title}\n\n| 指標 | 估計 | 95% 區間 |\n|---|---|---|")
        for s, t in (("other", "程式判非推論統計、人工判「有」"), ("inferential", "程式判推論統計、人工判「沒有」")):
            x, n, (lo, hi) = e[s]
            print(f"| {t} | {x}/{n} = {x / n:.1%} | {lo:.1%}–{hi:.1%} |")
        for k, t in NAMES.items():
            print(f"| {t}，加權 | {est[k]:.1%} | {ci[k][0]:.1%}–{ci[k][1]:.1%} |")


if __name__ == "__main__":
    main()
