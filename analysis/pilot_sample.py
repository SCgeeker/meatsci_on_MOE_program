#!/usr/bin/env python3
"""
試編（v0.2）與非推論統計抽查的抽樣，以及空白編碼表。只在 office 執行，輸出都在 data/，不進 git。

  uv run python analysis/pilot_sample.py            # 抽兩份清單、產生編碼表、複製 PDF
  uv run python analysis/pilot_sample.py --no-pdf   # 不複製 PDF

抽樣（執行前訂定）：
  - 試編：程式判 inferential 的報告抽 60 份；依 no 的順序做納入檢核，可編者滿 40 份即停。
  - 抽查：其餘標籤抽 100 份；依 no 的順序判讀，做滿 60 份即可先估計漏判率。
  - 兩者都先排除看過的報告：修規則時的試跑、保留樣本 60 份、人工抽查清單。
  - 依年度、學門排序（格內隨機）後系統抽樣，等機率；再隨機排序，所以從頭取任意份數仍是等機率樣本。
  - 權重 = 框架份數 ÷ 實際判讀份數，停止後才能計算；key 檔記錄框架份數。
  - 試編與抽查的報告不進正式樣本（id 在 *_key.csv）。

輸出：
  data/pilot_coding_H1.csv、_H2.csv  兩位編碼員各一份空白表；data/pilot_fields.csv 是欄位說明
  data/audit_blind.csv               格式同保留樣本判讀表，判準見 docs/holdout_coding.md
  data/pilot_key.csv、audit_key.csv  id 與抽樣資料
  data/pdfs_pilot_blind/、pdfs_audit_blind/
"""
from __future__ import annotations

import argparse
import csv
import random
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from corpus_tables import analysis_rows, latest, read_jsonl  # noqa: E402
from holdout_sample import blind_rows, seen_ids, write_csv  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SEED = 20261230  # 抽樣後不可更改
N_PILOT, N_AUDIT = 60, 100
CODEBOOK_REF = "origin/claude/project-thread-iqp3yl:codebook/manual_coding_v0.2_draft.yaml"  # PR #1，未合併
PREFILLED = ("project_id", "year", "project_duration", "template_version", "download_date", "file_sha256",
             "discipline", "school_type")


def systematic(frame: list[dict], n: int, seed: int) -> list[dict]:
    if len(frame) < n:
        sys.exit(f"可抽 {len(frame)} 份，少於 {n}。")
    rng = random.Random(seed)
    order = sorted(sorted(frame, key=lambda r: r["id"]), key=lambda r: (r["year"], r["discipline"], rng.random()))
    step, start = len(order) / n, rng.random()
    out = [order[int((start + k) * step)] for k in range(n)]
    rng.shuffle(out)
    return out


def excluded_ids(data: Path) -> set[str]:
    ids = seen_ids(data)
    for f in ("holdout_key.csv", "audit_list.csv"):
        p = data / f
        if not p.exists():
            sys.exit(f"缺少 {p}，無法排除看過的報告。")
        rows = list(csv.DictReader(p.open(newline="", encoding="utf-8-sig")))
        if not rows or "id" not in rows[0]:
            sys.exit(f"{p} 沒有 id 欄。")
        ids |= {r["id"] for r in rows}
    return ids


def coding_fields(cb: dict) -> list[dict]:
    """由 v0.2 草案展開欄位。透明度欄位另加頁碼與引文；分支欄位加上分支名稱。"""
    out, tv = [], " / ".join(map(str, cb["transparency_values"]))

    def add(section, name, spec):
        transparency = spec == "transparency_values"
        allowed = tv if transparency else " / ".join(map(str, spec)) if isinstance(spec, list) else str(spec)
        out.append({"field": name, "section": section, "allowed": allowed})
        if transparency:
            out.extend({"field": f"{name}__{x}", "section": section, "allowed": d}
                       for x, d in (("page", "PDF 頁碼"), ("quote", "explicit、vague 時逐字摘錄")))
    for sec, fields in cb["core"].items():
        for k, v in fields.items():
            add(sec, k, v)
    for br, d in cb["branches"].items():
        for k, v in (d.get("fields") or {}).items():
            add(f"分支 {br}", f"{br}.{k}", v)
    names = [f["field"] for f in out]
    if dup := {x for x in names if names.count(x) > 1}:
        sys.exit(f"編碼本欄位重複：{dup}")
    return out


def coding_sheet(sample: list[dict], fields: list[dict], codes: dict[str, str]) -> list[dict]:
    out = []
    for k, r in enumerate(sample, 1):
        pre = {**r, "project_id": codes.get(r["id"]) or "", "file_sha256": r["sha256"], "download_date": (r["fetched_at"] or "")[:10]}
        out.append({"no": k, "pdf": f"{k:03d}.pdf",
                    **{f["field"]: pre[f["field"]] if f["field"] in PREFILLED else "" for f in fields}, "note": ""})
    return out


def key_rows(sample: list[dict], frame_n: int) -> list[dict]:
    return [{"no": k, "id": r["id"], "year": r["year"], "discipline": r["discipline"], "method_label": r["method_label"],
             "frame_n": frame_n, "drawn_n": len(sample)} for k, r in enumerate(sample, 1)]


def main():
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--screen", type=Path, default=DATA / "screen_v011.jsonl")
    ap.add_argument("--pdf-dir", type=Path, default=DATA / "pdfs_v011")
    ap.add_argument("--codebook", type=Path, help="v0.2 草案路徑；未給則從 PR #1 分支讀取")
    ap.add_argument("--no-pdf", action="store_true")
    a = ap.parse_args()

    text = a.codebook.read_text(encoding="utf-8") if a.codebook else subprocess.run(
        ["git", "show", CODEBOOK_REF], cwd=ROOT, capture_output=True, check=True).stdout.decode("utf-8")
    fields = coding_fields(yaml.safe_load(text))
    screen = latest(read_jsonl(a.screen))
    skip = excluded_ids(DATA)
    rows = [r for r in analysis_rows(screen) if r["id"] not in skip]
    pilot_frame = [r for r in rows if r["method_label"] == "inferential"]
    audit_frame = [r for r in rows if r["method_label"] != "inferential"]
    pilot, audit = systematic(pilot_frame, N_PILOT, SEED), systematic(audit_frame, N_AUDIT, SEED + 1)

    def src(r):
        return a.pdf_dir / f"{r['year']}_{r['id']}.pdf"
    if not a.no_pdf and (gone := [src(r).name for r in pilot + audit if not src(r).exists()]):
        sys.exit(f"缺少 PDF：{gone}")
    outputs = {
        "pilot_fields.csv": fields,
        **{f"pilot_coding_{h}.csv": coding_sheet(pilot, fields, {i: r.get("project_code") for i, r in screen.items()}) for h in ("H1", "H2")},
        "pilot_key.csv": key_rows(pilot, len(pilot_frame)),
        "audit_blind.csv": [{**r, "pdf": f"{r['no']:03d}.pdf"} for r in blind_rows(audit)],
        "audit_key.csv": key_rows(audit, len(audit_frame))}
    if old := [f for f in outputs if (DATA / f).exists()]:
        sys.exit(f"已存在 {old}，不重抽。")
    for f, r in outputs.items():
        write_csv(DATA / f, r)
    if not a.no_pdf:
        for name, sample in (("pdfs_pilot_blind", pilot), ("pdfs_audit_blind", audit)):
            d = DATA / name
            d.mkdir(exist_ok=True)
            for k, r in enumerate(sample, 1):
                shutil.copyfile(src(r), d / f"{k:03d}.pdf")
    print(f"排除看過的 {len(skip)} 份；試編 {len(pilot)}/{len(pilot_frame)}，抽查 {len(audit)}/{len(audit_frame)}；"
          f"編碼欄位 {len(fields)} 個 → data/")


if __name__ == "__main__":
    main()
