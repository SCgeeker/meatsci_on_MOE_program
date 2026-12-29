#!/usr/bin/env python3
"""
正式編碼份數的模擬：痕跡指標的年度趨勢與學門差異（全部是假資料，不讀 data/）。

  uv run --with numpy python analysis/trace_trend_sim.py --out docs/trace_trend_simulation.md

指標是二元的「焦點檢定對應報告自己列的研究問題」。真實資料只用到已公布的分組數字
（docs/method_distribution.md）：108、114 年度校正後的推論統計比例，以及各學門的份數與程式標籤比例。

假設（都不是研究結果，可改）：
  - 情境：原有使用者的對應比例維持在起點，新增使用者的對應比例是 0（全無）或起點的一半（減半）。
    108 到 114 年度推論統計比例由 43.7% 升到 59.9%，所以 114 年度約 27% 的使用者是「新增」。
    這裡假設報告總數與原有使用者的組成不變。年度間在 logit 尺度上線性變化。
  - 抽到的報告有 13% 因誤判不納入；編碼沒有誤差。編碼若有誤差，偵測機率會更低。
  - 學門間 logit 標準差 0.4，模型視為已知；每學門至少抽 30 份，但不超過可抽份數的七成。
  - 年度配置：107 年度 10%；108、109、113、114 各 18%；110–112 各 6%。107 年度只用於整體比例。
  - 趨勢模型：logit(對應) = 截距 + 年度 + 學門；學門模型再加「學門的推論統計比例」。MAP 與 Laplace 近似。
"""
import argparse
import math
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

YEARS = np.arange(107, 115)
YEAR_N = np.array([1003, 1276, 1314, 1543, 1546, 1508, 901, 909], float)
YEAR_SHARE = np.array([.435, .487, .530, .546, .607, .594, .588, .680])      # 程式標籤，用於母體權重
ALLOC = np.array([.10, .18, .18, .06, .06, .06, .18, .18])
DISC_N = np.array([611, 30, 655, 1178, 1393, 1378, 1147, 315, 396, 239, 400, 1365, 893], float)
DISC_SHARE = np.array([.491, .733, .434, .369, .711, .430, .616, .483, .722, .569, .458, .575, .789])
NEW = 1 - 43.7 / 59.9
SD, INELIGIBLE, REPS, SEED, MIN_DISC = 0.4, 0.13, 1000, 20261229, 30
SIZES = (400, 600, 800, 1000)
logit = lambda p: math.log(p / (1 - p))  # noqa: E731


def disc_alloc(n):
    """各學門抽樣份數：依可抽份數比例，但有下限與上限。"""
    cap = DISC_N * DISC_SHARE * .7
    lo = np.minimum(MIN_DISC, cap)
    k = np.clip(n * cap / cap.sum(), lo, cap)
    for _ in range(100):
        free = (k > lo) & (k < cap)
        k[free] -= (k.sum() - n) * k[free] / k[free].sum()
        k = np.clip(k, lo, cap)
    return k


def fit(X, y, sds):
    prec = np.diag(1 / np.array(sds) ** 2)
    b = np.zeros(X.shape[1])
    for _ in range(50):
        p = 1 / (1 + np.exp(-X @ b))
        H = X.T @ (X * (p * (1 - p))[:, None]) + prec
        step = np.linalg.solve(H, X.T @ (y - p) - prec @ b)
        b += step
        if np.abs(step).max() < 1e-8:
            break
    return b, np.sqrt(np.diag(np.linalg.inv(H)))


def detect(job):
    """kind=year：起點、終點為 108 與 114 年度；kind=disc：為推論統計比例最低與最高的學門。"""
    kind, n, p0, p1, seed = job
    rng = np.random.default_rng(seed)
    pd = disc_alloc(n) / n
    s = (DISC_SHARE - DISC_SHARE.min()) / np.ptp(DISC_SHARE)
    hits = 0
    for _ in range(REPS):
        m = rng.binomial(n, 1 - INELIGIBLE)
        yr, d = rng.choice(YEARS, m, p=ALLOC), rng.choice(13, m, p=pd)
        keep = yr >= 108
        yr, d = yr[keep], d[keep]
        x = (yr - 108) / 6 if kind == "year" else s[d]
        eta = logit(p0) + (logit(p1) - logit(p0)) * x + rng.normal(0, SD, 13)[d]
        y = rng.random(len(x)) < 1 / (1 + np.exp(-eta))
        cols, sds = [np.ones(len(x)), (yr - 111) / 6], [2.5, 2.5]
        if kind == "disc":
            cols.append(s[d])
            sds.append(2.5)
        b, se = fit(np.column_stack([*cols, np.eye(13)[d]]), y, [*sds, *[SD] * 13])
        j = 1 if kind == "year" else 2
        hits += abs(b[j]) > 1.96 * se[j]
    return hits / REPS


def precision(n):
    """整體比例（107–114，依母體加權）與單一學門（最小下限、最大）的 95% 區間半寬，真實比例 60%。"""
    pop_y, pop_d = YEAR_N * YEAR_SHARE, DISC_N * DISC_SHARE
    k = disc_alloc(n)
    deff = ((pop_y / pop_y.sum()) ** 2 / ALLOC).sum() * ((pop_d / pop_d.sum()) ** 2 / (k / n)).sum()
    dy = ((pop_y / pop_y.sum()) ** 2 / ALLOC).sum()
    h = lambda m, e: 196 * math.sqrt(.24 * e / (m * (1 - INELIGIBLE)))  # noqa: E731
    return h(n, deff), h(30, dy), h(k.max(), dy)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    cases = [("沒有變化", .7, .7)]
    cases += [(f"新增者全無對應：{p:.0%}→{p * (1 - NEW):.0%}", p, p * (1 - NEW)) for p in (.6, .7, .8)]
    cases += [(f"新增者對應減半：70%→{.7 * (1 - NEW / 2):.0%}", .7, .7 * (1 - NEW / 2))]
    dcases = [("沒有關聯", .6, .6), ("70%→50%", .7, .5), ("75%→45%", .75, .45)]
    jobs = [("year", n, p, q, SEED + i * 10 + n) for n in SIZES for i, (_, p, q) in enumerate(cases)]
    jobs += [("disc", n, p, q, SEED + 500 + i * 10 + n) for n in SIZES for i, (_, p, q) in enumerate(dcases)]
    with ProcessPoolExecutor() as ex:
        res = dict(zip(jobs, ex.map(detect, jobs)))
    get = lambda kind, n: [f"{v:.0%}" for j, v in res.items() if j[0] == kind and j[1] == n]  # noqa: E731
    out = ["# 正式編碼份數的模擬", "",
           "由 `analysis/trace_trend_sim.py` 以假資料產生，不含任何編碼結果。假設見程式檔頭。", "",
           "## 年度趨勢（108–114 年度）", "",
           "年度斜率的 95% 區間排除 0 的比例。「沒有變化」是誤報率。", "",
           "| 抽出份數 | " + " | ".join(c[0] for c in cases) + " |", "|---" * (len(cases) + 1) + "|"]
    out += [f"| {n} | " + " | ".join(get("year", n)) + " |" for n in SIZES]
    out += ["", "## 學門差異", "",
            "「學門的推論統計比例」與「對應比例」的關聯，95% 區間排除 0 的比例。箭頭是比例最低到最高的學門。", "",
            "| 抽出份數 | " + " | ".join(c[0] for c in dcases) + " |", "|---" * (len(dcases) + 1) + "|"]
    out += [f"| {n} | " + " | ".join(get("disc", n)) + " |" for n in SIZES]
    out += ["", "## 估計精確度（107–114 年度）", "",
            "真實比例 60% 時，95% 區間的半寬（百分點），已計入加權造成的損失。", "",
            "| 抽出份數 | 整體 | 抽 30 份的學門 | 份數最多的學門 |", "|---|---|---|---|"]
    out += [f"| {n} | " + " | ".join(f"±{v:.0f}" for v in precision(n)) + " |" for n in SIZES]
    out += ["", "抽 600 份時各學門份數（依 method_distribution.md 的順序）："
            + "、".join(str(round(v)) for v in disc_alloc(600))]
    Path(a.out).write_text("\n".join(out) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
