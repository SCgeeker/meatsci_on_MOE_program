"""tpr_site 讀取 JSONL 的測試（不連網，資料為虛構）。

PDF 文字與清單可能含 U+2028、U+0085；str.splitlines() 會把一筆切成兩行而中斷續傳。
"""
import contextlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scraper"), str(ROOT / "analysis")]
import tpr_site as ts  # noqa: E402
from method_screen import EXTRACT_VERSION  # noqa: E402

ODD = "甲\u2028乙\u0085丙"


def write(p, rows):
    p.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return str(p)


def recs(n=3):
    return [{"id": f"r{i}", "projectYear": 107, "publishDate": "2020/01/01", "projectName": ODD, "_page": 1} for i in range(n)]


def test_load_todo_keeps_records_whole(tmp_path):
    all_, todo = ts.load_todo(NS(records=write(tmp_path / "r.jsonl", recs()), years=None))
    assert [r["id"] for r in all_] == [r["id"] for r in todo] == ["r0", "r1", "r2"]
    assert todo[0]["projectName"] == ODD


def test_crawl_counts_existing_records(tmp_path):
    with pytest.raises(SystemExit, match="已有 3 筆"):
        ts.cmd_crawl(NS(out=write(tmp_path / "r.jsonl", recs()), resume=False))


def test_abstracts_resume_retries_only_failed(tmp_path, monkeypatch):
    done = [{"id": "r0", "method_text": ODD, "extract_version": EXTRACT_VERSION}, {"id": "r1", "error": ODD}]
    asked = []
    monkeypatch.setattr(ts, "sync_playwright", lambda: contextlib.nullcontext())
    monkeypatch.setattr(ts, "launch", lambda p, a: (NS(close=lambda: None), None))
    monkeypatch.setattr(ts, "fetch_pdf", lambda ctx, o, r, t: (asked.append(r["id"]), (None, {"id": r["id"], "error": "x"}))[1])
    ts.cmd_abstracts(NS(no_pdf=True, keep="none", out=write(tmp_path / "s.jsonl", done), pdf_dir=str(tmp_path),
                        records=write(tmp_path / "r.jsonl", recs()), years=None, limit=0, url=ts.BASE, template=None, delay=0))
    assert asked == ["r1", "r2"]
