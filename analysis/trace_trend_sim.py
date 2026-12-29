#!/usr/bin/env python3
"""
痕跡指標年度趨勢的偵測機率模擬（全部是假資料，不讀 data/）。供計畫書草稿的樣本數討論使用。

  uv run --with numpy python analysis/trace_trend_sim.py --out docs/trace_trend_simulation.md

假設（都不是研究結果，可改）：
  - 指標是二元的「焦點檢定對應報告自己列的研究問題」，111 年度的真實比例設 60%。
  - 只用 108–114 年度，因為 107 年度的報告範本沒有「研究問題」章。
  - 抽到的報告有 13% 因誤判不納入；其餘都能判斷這項指標。
  - 學門 14 類、大小不均，學門間 logit 標準差 0.4，且視為已知。
  - 模型：logit(對應) = 截距 + 年度（線性）+ 學門；MAP 與 Laplace 近似，做法同
    claude/project-thread-ok8hky 分支的 analysis/precision_sim.py。
"""
import argparse
import math
from pathlib import Path

import numpy as np

YEARS = np.arange(108, 115)
YEAR_N = np.array([1276, 1314, 1543, 1546, 1508, 901, 909], float)
DISC_W = np.geomspace(8, 1, 14)
SD, INELIGIBLE, BASE, REPS, SEED = 0.4, 0.13, 0.60, 1500, 20261229
ALLOC = {
    "依各年度份數": YEAR_N / YEAR_N.sum(),
    "各年度相等": np.ones(7) / 7,
    "加重兩端年度": np.array([.20, .20, .05, .10, .05, .20, .20]),
}


def slope(x, d, y):
    """年度斜率的估計值與標準誤。"""
    X = np.column_stack([np.ones(len(x)), x, np.eye(14)[d]])
    prec = np.diag([1 / 2.5 ** 2] * 2 + [1 / SD ** 2] * 14)
    b = np.zeros(16)
    for _ in range(50):
        p = 1 / (1 + np.exp(-X @ b))
        H = X.T @ (X * (p * (1 - p))[:, None]) + prec
        step = np.linalg.solve(H, X.T @ (y - p) - prec @ b)
        b += step
        if np.abs(step).max() < 1e-8:
            break
    return b[1], math.sqrt(np.linalg.inv(H)[1, 1])


def detect(n, alloc, ratio, rng):
    hits = 0
    for _ in range(REPS):
        m = rng.binomial(n, 1 - INELIGIBLE)
        x = (rng.choice(YEARS, m, p=alloc) - 111) / 6
        d = rng.choice(14, m, p=DISC_W / DISC_W.sum())
        eta = math.log(BASE / (1 - BASE)) - math.log(ratio) * x + rng.normal(0, SD, 14)[d]
        b, s = slope(x, d, rng.random(m) < 1 / (1 + np.exp(-eta)))
        hits += abs(b) > 1.96 * s
    return hits / REPS


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    rng = np.random.default_rng(SEED)
    ends = {r: [100 * o / (1 + o) for o in (1.5 * r ** .5, 1.5 / r ** .5)] for r in (1.5, 2, 3)}
    out = ["# 痕跡指標年度趨勢的偵測機率", "",
           "由 `analysis/trace_trend_sim.py` 以假資料產生，不含任何真實結果。假設見程式檔頭。", "",
           "數字是年度斜率的 95% 區間排除 0 的比例。「沒有變化」一欄是誤報率。", "",
           "| 年度配置 | 抽出份數 | 沒有變化 | " + " | ".join(f"{e[0]:.0f}% 降到 {e[1]:.0f}%" for e in ends.values()) + " |",
           "|---|---|---|---|---|---|"]
    for name, alloc in ALLOC.items():
        for n in (400, 600, 800):
            out.append(f"| {name} | {n} | " + " | ".join(f"{detect(n, alloc, r, rng):.0%}" for r in (1, 1.5, 2, 3)) + " |")
    Path(a.out).write_text("\n".join(out) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
