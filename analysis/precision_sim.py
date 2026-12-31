#!/usr/bin/env python3
"""
正式編碼樣本數的模擬（全部是假資料，不讀 data/）。

  uv run python analysis/precision_sim.py --out docs/sample_size_simulation.md

假設（都不是研究結果，可改）：
  - 焦點結果是二元的「設計—模型嚴重不符」。真實比例設 20%、40%、60%。
  - 抽到的報告有 13% 因誤判不納入，納入者有 20% 無法判斷符合度；樣本數以「抽出份數」計。
  - 年度依 2026-12-29 的實際份數比例；學門 14 類，大小不均（最大類約為最小類的 8 倍），學門間 logit 標準差 0.4。
  - 分析模型：logit(不符) = 截距 + 年度（線性）+ 學門（Normal(0, 0.4) 先驗）；MAP 與 Laplace 近似。
    這是 research_plan §5 階層模型的簡化版：學門標準差視為已知，未含學校類型，也不是有序模型。
  - 編碼員一致性：兩位編碼員、二元、不符比例 40%，Krippendorff's α 的 95% 範圍由重複模擬得出。
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np

YEAR_N = {107: 1003, 108: 1276, 109: 1314, 110: 1543, 111: 1546, 112: 1508, 113: 901, 114: 909}
DISC_W = np.geomspace(8, 1, 14)
SD, INELIGIBLE, NOT_ASSESSABLE, SEED = 0.4, 0.13, 0.20, 20261231


def simulate(n: int, base: float, or_span: float, rng) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """回傳（年度 −0.5–0.5, 學門, 結果）。or_span 是 114 對 107 年度的勝算比。"""
    m = rng.binomial(n, (1 - INELIGIBLE) * (1 - NOT_ASSESSABLE))
    y = rng.choice(list(YEAR_N), m, p=np.array(list(YEAR_N.values())) / sum(YEAR_N.values()))
    x, d = (y - 110.5) / 7, rng.choice(14, m, p=DISC_W / DISC_W.sum())
    eta = math.log(base / (1 - base)) + math.log(or_span) * x + rng.normal(0, SD, 14)[d]
    return x, d, rng.random(m) < 1 / (1 + np.exp(-eta))


def fit(x, d, y) -> tuple[np.ndarray, np.ndarray]:
    X = np.column_stack([np.ones(len(x)), x, np.eye(14)[d]])
    prec = np.diag([1 / 2.5 ** 2, 1 / 2.5 ** 2] + [1 / SD ** 2] * 14)  # 截距與斜率 Normal(0, 2.5)
    b = np.zeros(16)
    for _ in range(50):
        p = 1 / (1 + np.exp(-X @ b))
        H = X.T @ (X * (p * (1 - p))[:, None]) + prec
        step = np.linalg.solve(H, X.T @ (y - p) - prec @ b)
        b += step
        if np.abs(step).max() < 1e-8:
            break
    return b, np.linalg.inv(H)


def one(n, base, or_span, rng) -> tuple[float, bool, float]:
    """整體比例的區間寬度、年度斜率區間是否排除 0、最小學門的區間寬度。"""
    x, d, y = simulate(n, base, or_span, rng)
    b, V = fit(x, d, y)
    p = y.mean()
    slope = abs(b[1]) > 1.96 * math.sqrt(V[1, 1])
    c = np.zeros(16)
    c[[0, 15]] = 1
    m, s = c @ b, math.sqrt(c @ V @ c)
    inv = lambda t: 1 / (1 + math.exp(-t))  # noqa: E731
    return 2 * 1.96 * math.sqrt(p * (1 - p) / len(y)), slope, inv(m + 1.96 * s) - inv(m - 1.96 * s)


def alpha_binary(a: np.ndarray, b: np.ndarray) -> float:
    """兩位編碼員、無缺漏的名義 Krippendorff's α。"""
    n = 2 * len(a)
    ones = a.sum() + b.sum()
    de = 2 * ones * (n - ones) / (n * (n - 1))
    return 1 - (a != b).mean() / de if de else math.nan


def alpha_range(n: int, target: float, rng, base=0.4, reps=4000) -> tuple[float, float]:
    # 兩人各以機率 q 照真值編、否則依 base 隨機編：母體 α = q²
    q = math.sqrt(target)
    t = rng.random((reps, n)) < base
    coders = [np.where(rng.random((reps, n)) < q, t, rng.random((reps, n)) < base) for _ in range(2)]
    v = [alpha_binary(x, y) for x, y in zip(*coders)]
    return tuple(np.nanquantile(v, [0.025, 0.975]))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--reps", type=int, default=1000)
    ap.add_argument("--out", type=Path, default=Path("docs/sample_size_simulation.md"))
    a = ap.parse_args()
    rng = np.random.default_rng(SEED)
    sizes = (100, 200, 300, 400, 600, 800)
    L = ["# 正式編碼樣本數模擬", "", "由 `analysis/precision_sim.py` 以假資料產生，不含任何真實結果。假設見程式檔頭。", "",
         "## 整體比例與學門估計的精確度", "", "數字是 95% 區間全寬的中位數（百分點）。", "",
         "| 抽出份數 | 可判斷份數（平均） | 整體，真實 20% | 整體，真實 40% | 整體，真實 60% | 最小學門，真實 40% |", "|---|---|---|---|---|---|"]
    for n in sizes:
        r = {b: [one(n, b, 1.0, rng) for _ in range(a.reps)] for b in (0.2, 0.4, 0.6)}
        w = {b: np.median([x[0] for x in v]) * 100 for b, v in r.items()}
        L.append(f"| {n} | {n * (1 - INELIGIBLE) * (1 - NOT_ASSESSABLE):.0f} | " + " | ".join(f"{w[b]:.0f}" for b in w)
                 + f" | {np.median([x[2] for x in r[0.4]]) * 100:.0f} |")
    L += ["", "## 偵測年度趨勢的機率", "", "114 對 107 年度的勝算比為下列數值、真實比例 40% 時，斜率的 95% 區間排除 0 的比例。勝算比 1 是誤報率。", "",
          "| 抽出份數 | 1.0 | 1.5 | 2.0 | 3.0 |", "|---|---|---|---|---|"]
    for n in sizes:
        L.append(f"| {n} | " + " | ".join(f"{np.mean([one(n, 0.4, o, rng)[1] for _ in range(a.reps)]):.0%}" for o in (1, 1.5, 2, 3)) + " |")
    L += ["", "## 編碼員一致性的精確度", "", "兩位編碼員共同編碼 n 份時，α 估計值的 95% 範圍。", "",
          "| 共同編碼份數 | 真實 α = 0.67 | 真實 α = 0.80 |", "|---|---|---|"]
    for n in (20, 40, 60, 100, 150, 200):
        L.append(f"| {n} | " + " | ".join("{:.2f}–{:.2f}".format(*alpha_range(n, t, rng)) for t in (0.67, 0.8)) + " |")
    a.out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
