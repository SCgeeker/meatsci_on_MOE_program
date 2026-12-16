#!/usr/bin/env python3
"""
成果報告預篩：從 PDF 抽文字，標記「研究設計線索」「統計模型線索」「報告完整度」，
並依 codebook/design_model_fit.yaml 的規則產生「候選不符合」旗標，供人工編碼前分流。

注意：這是 *預篩*，不是最終編碼。關鍵字命中只代表「報告中出現該詞」，
所有旗標都必須由編碼員閱讀原文確認（見 docs/research_plan.md 的編碼流程）。

用法：
  python analysis/prescreen_reports.py data/pdfs --out data/prescreen.csv
  python analysis/prescreen_reports.py some_report.txt --out /tmp/x.csv    # 也接受 .txt
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CODEBOOK = ROOT / "codebook" / "design_model_fit.yaml"


def load_text(path: Path, max_pages: int) -> tuple[str, int, bool]:
    if path.suffix.lower() == ".txt":
        t = path.read_text(encoding="utf-8", errors="ignore")
        return t, 0, False
    import pdfplumber
    parts, n = [], 0
    with pdfplumber.open(path) as pdf:
        n = len(pdf.pages)
        for pg in pdf.pages[:max_pages]:
            parts.append(pg.extract_text() or "")
    text = "\n".join(parts)
    scanned = n > 0 and len(text.strip()) < 200 * min(n, 3)  # 幾乎抽不到字 → 可能是掃描檔，需 OCR
    return text, n, scanned


def normalise(t: str) -> str:
    t = t.replace("　", " ")
    t = re.sub(r"[ \t]+", " ", t)
    # PDF 中文常被斷行；移除中文字之間的換行
    t = re.sub(r"(?<=[一-鿿])\n(?=[一-鿿])", "", t)
    return t


def compile_cues(cb: dict) -> dict[str, dict[str, re.Pattern]]:
    out = {}
    for group in ("design_cues", "model_cues", "reporting_cues"):
        out[group] = {k: re.compile("|".join(v), re.I) for k, v in cb[group].items()}
    return out


def eval_rule(expr: str, flags: dict[str, bool]) -> bool:
    # 規則是只含旗標名稱與 and/or/not/括號 的布林運算式
    names = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", expr)) - {"and", "or", "not"}
    env = {n: bool(flags.get(n, False)) for n in names}
    return bool(eval(expr, {"__builtins__": {}}, env))


def prescreen(path: Path, cues, rules, max_pages: int) -> dict:
    text, n_pages, scanned = load_text(path, max_pages)
    text = normalise(text)
    row = {"file": path.name, "n_pages": n_pages, "n_chars": len(text), "likely_scanned": scanned}
    flags = {}
    for group, pats in cues.items():
        for k, pat in pats.items():
            hits = pat.findall(text)
            flags[k] = bool(hits)
            row[f"{group[:-5]}:{k}"] = len(hits)
    # 統計量數字報告（t(df)=、F(df1,df2)=、p<）
    row["n_stat_strings"] = len(re.findall(r"\b[tFχ]\s*[\(（]\s*\d", text)) + \
        len(re.findall(r"\bp\s*[<=＜＝]\s*\.?\d", text, re.I))
    ns = [int(x) for x in re.findall(r"[Nn]\s*[=＝]\s*(\d{1,5})", text)]
    row["max_reported_n"] = max(ns) if ns else ""
    flags["is_quantitative"] = row["n_stat_strings"] >= 2 or any(
        flags.get(k) for k in ("t_test_paired", "t_test_independent", "anova_oneway",
                               "ancova", "anova_mixed_rm", "regression", "multilevel"))
    row["is_quantitative"] = flags["is_quantitative"]
    triggered = [r["id"] for r in rules if eval_rule(r["when"], flags)]
    row["candidate_flags"] = ";".join(triggered)
    return row


def main():
    for _s in (sys.stdout, sys.stderr):  # Windows cp950 主控台：無法顯示的字元改成 ?
        _s.reconfigure(errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("inputs", nargs="+", help="PDF/TXT 檔或資料夾")
    ap.add_argument("--out", default="data/prescreen.csv")
    ap.add_argument("--max-pages", type=int, default=80)
    a = ap.parse_args()

    cb = yaml.safe_load(CODEBOOK.read_text(encoding="utf-8"))
    cues, rules = compile_cues(cb), cb["mismatch_rules"]

    files = []
    for x in map(Path, a.inputs):
        files += sorted(x.glob("*.pdf")) + sorted(x.glob("*.txt")) if x.is_dir() else [x]
    rows = []
    for i, f in enumerate(files, 1):
        try:
            rows.append(prescreen(f, cues, rules, a.max_pages))
        except Exception as e:
            rows.append({"file": f.name, "error": str(e)})
        if i % 50 == 0:
            print(f"{i}/{len(files)}", file=sys.stderr)

    keys = sorted({k for r in rows for k in r}, key=lambda k: (k != "file", k))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    nq = sum(1 for r in rows if r.get("is_quantitative"))
    nf = sum(1 for r in rows if r.get("candidate_flags"))
    print(f"{len(rows)} 份報告；量化 {nq}；有候選不符旗標 {nf} → {a.out}")


if __name__ == "__main__":
    main()
