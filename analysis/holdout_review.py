#!/usr/bin/env python3
"""
保留樣本盲評網頁（只在本機 127.0.0.1 執行，不連外）。

  uv run python analysis/holdout_review.py        # 開啟 http://127.0.0.1:8765

逐篇看 data/pdfs_holdout_blind/ 的 PDF，答案即時存回 data/holdout_blind.csv。
每次啟動先備份判讀表（data/holdout_blind_backup_*.csv）。填寫時不要同時用 Excel 開啟判讀表。
為維持盲評，伺服器只讀判讀表與編號 PDF，不讀標籤對照檔。
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shutil
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COLS = ["no", "pdf", "has_inferential", "test_named", "evidence_page", "note"]
HAS = ("", "有", "沒有", "無法判斷")
NAMED = ("", "寫明", "只說顯著", "不適用")


def read_rows(p: Path) -> list[dict]:
    with p.open(newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    if not rows or list(rows[0]) != COLS:
        sys.exit(f"{p} 的欄位不符，應為 {COLS}。")
    return rows


def write_rows(p: Path, rows: list[dict]) -> None:
    """先寫暫存檔再取代，中途失敗不會留下半份判讀表。"""
    tmp = p.with_name("holdout_blind.tmp")
    with tmp.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS)
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, p)


def check(ans: dict, rows: list[dict]) -> str | None:
    if set(ans) != set(COLS) - {"pdf"} or not all(isinstance(v, str) for v in ans.values()):
        return "欄位不符"
    if ans["no"] not in {r["no"] for r in rows}:
        return "沒有這個編號"
    if ans["has_inferential"] not in HAS or ans["test_named"] not in NAMED:
        return "答案不在選項內"
    if ans["has_inferential"] in ("沒有", "無法判斷") and ans["test_named"] not in ("", "不適用"):
        return "沒有或無法判斷時，檢定寫法應為「不適用」"
    return None


def make_server(data: Path, port: int) -> ThreadingHTTPServer:
    sheet, pdfs, lock = data / "holdout_blind.csv", data / "pdfs_holdout_blind", threading.Lock()
    read_rows(sheet)
    shutil.copyfile(sheet, data / f"holdout_blind_backup_{time.strftime('%Y%m%d_%H%M%S')}.csv")

    class Handler(BaseHTTPRequestHandler):
        def reply(self, code: int, body, ctype="application/json; charset=utf-8"):
            if not isinstance(body, bytes):
                body = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def local(self) -> bool:
            """拒絕其他網站透過瀏覽器存取本機伺服器。"""
            p = self.server.server_address[1]
            hosts = {f"127.0.0.1:{p}", f"localhost:{p}"}
            origin = self.headers.get("Origin")
            if self.headers.get("Host") in hosts and (not origin or origin.removeprefix("http://") in hosts):
                return True
            self.reply(403, {"error": "只接受本機連線"})
            return False

        def do_GET(self):
            if not self.local():
                return
            path = self.path.split("?")[0]
            if path == "/":
                return self.reply(200, (Path(__file__).with_suffix(".html")).read_bytes(), "text/html; charset=utf-8")
            if path == "/api/rows":
                with lock:
                    return self.reply(200, read_rows(sheet))
            m = re.fullmatch(r"/pdf/(\d{2,3}\.pdf)", path)
            if m and (pdfs / m.group(1)).is_file():
                return self.reply(200, (pdfs / m.group(1)).read_bytes(), "application/pdf")
            self.reply(404, {"error": "找不到"})

        def do_POST(self):
            if not self.local():
                return
            if self.path != "/api/save":
                return self.reply(404, {"error": "找不到"})
            try:
                ans = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 100_000)))
                assert isinstance(ans, dict)
            except (ValueError, AssertionError):
                return self.reply(400, {"error": "格式錯誤"})
            with lock:
                rows = read_rows(sheet)
                if err := check(ans, rows):
                    return self.reply(400, {"error": err})
                next(r for r in rows if r["no"] == ans["no"]).update(ans)
                try:
                    write_rows(sheet, rows)
                except OSError as e:
                    return self.reply(500, {"error": f"無法寫入判讀表，請先關閉正在開啟它的 Excel（{type(e).__name__}）"})
            self.reply(200, {"ok": True})

        def log_message(self, *a):
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main():
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-open", action="store_true", help="不自動開啟瀏覽器")
    a = ap.parse_args()
    s = make_server(ROOT / "data", a.port)
    url = f"http://127.0.0.1:{a.port}/"
    print(f"盲評網頁：{url}（按 Ctrl+C 結束）", flush=True)
    if not a.no_open:
        webbrowser.open(url)
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
