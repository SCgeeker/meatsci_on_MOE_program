#!/usr/bin/env python3
"""
tpr.moe.edu.tw 成果報告專用爬蟲（依 2026-12 探勘結果撰寫）

網站結構（見 data/probe/）：
  * Next.js（App Router）。清單資料以 RSC payload 嵌在 HTML 的 self.__next_f.push(...) 中，
    每筆含 id(GUID)、projectYear、domainName、schoolType、publishDate… 比畫面表格完整。
  * 分頁：按鈕 aria-label="前往下一頁" / "前往第 N 頁"（無網址連結）。
  * PDF：button.table-link，按下「另開新視窗」。未公開者顯示「延後公開」。

子命令：
  discover  深入探勘（只需跑一次）：換頁時的請求、?page=N 是否有效、點 PDF 後的網址/請求、
            JS 中出現的 /heeact/api/ 端點。結果存 data/discover/，請推上 repo。
  crawl     逐頁擷取結構化清單 → data/records.jsonl（可 --resume）
  pdfs      依 records.jsonl 下載已公開的 PDF（需 discover 找到的網址樣板 --template）

用法：
  uv run python scraper/tpr_site.py discover --channel msedge
  uv run python scraper/tpr_site.py crawl --channel msedge --max-pages 3
  uv run python scraper/tpr_site.py crawl --channel msedge --resume
  uv run python scraper/tpr_site.py pdfs --channel msedge --template "https://.../{id}"
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import date
from pathlib import Path

from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout

BASE = "https://tpr.moe.edu.tw/zh/result/report"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0 Safari/537.36 meta-science-research-crawler")
NEXT_SEL = 'button[aria-label="前往下一頁"]'
PDF_SEL = "button.table-link"
PUSH_RE = re.compile(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)')
API_RE = re.compile(r'["\'`](/heeact/api/[A-Za-z0-9_/\-{}$.]+)')
FIELDS = ["id", "projectYear", "domainName", "totalYear", "schoolType", "schoolName", "deptName",
          "teacherName", "teacherJobTitle", "projectName", "publishDate", "status", "excellentPlanYear"]


# --------------------------------------------------------------------------- RSC 解析
def rsc_text_from_html(html: str) -> str:
    """把 HTML 中所有 self.__next_f.push([1,"..."]) 的字串解碼後串起來。"""
    out = []
    for m in PUSH_RE.finditer(html):
        try:
            out.append(json.loads(m.group(1)))
        except json.JSONDecodeError:
            pass
    return "".join(out)


def extract_payload(text: str) -> tuple[int | None, list[dict]]:
    """在 RSC 文字（HTML 解碼後，或 text/x-component 回應）中找 totalCount 與 data 陣列。"""
    dec = json.JSONDecoder()
    for m in re.finditer(r'"totalCount"\s*:\s*(\d+)', text):
        k = text.find('"data"', m.end())
        if k < 0 or k - m.end() > 500:
            continue
        b = text.find("[", k)
        try:
            arr, _ = dec.raw_decode(text, b)
        except json.JSONDecodeError:
            continue
        if isinstance(arr, list) and arr and isinstance(arr[0], dict) and "id" in arr[0]:
            return int(m.group(1)), arr
    return None, []


def records_from_page(page) -> tuple[int | None, list[dict]]:
    return extract_payload(rsc_text_from_html(page.content()))


# --------------------------------------------------------------------------- 瀏覽器
def launch(p, a):
    kw = {"headless": not a.headed}
    if a.executable:
        kw["executable_path"] = a.executable
    elif a.channel:
        kw["channel"] = a.channel
    browser = p.chromium.launch(**kw)
    ctx = browser.new_context(user_agent=UA, accept_downloads=True, locale="zh-TW")
    return browser, ctx


def settle(page, ms=800):
    try:
        page.wait_for_load_state("networkidle", timeout=20000)
    except PWTimeout:
        pass
    page.wait_for_timeout(ms)


def first_row_title(page) -> str:
    loc = page.locator('td[data-label="計畫名稱"]').first
    return loc.inner_text() if loc.count() else ""


# --------------------------------------------------------------------------- discover
def save_partial(out: Path, report: dict, log: list):
    (out / "network_log.json").write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "discover_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")


def cmd_discover(a):
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    log, api_hits = [], {}
    report = {}

    with sync_playwright() as p:
        browser, ctx = launch(p, a)
        page = ctx.new_page()

        def on_resp(r):
            rt = r.request.resource_type
            ct = r.headers.get("content-type", "")
            e = {"t": round(time.time(), 2), "method": r.request.method, "url": r.url, "status": r.status,
                 "type": rt, "ct": ct, "post": (r.request.post_data or "")[:2000],
                 "req_headers": {k: v for k, v in r.request.headers.items()
                                 if k.lower() in ("next-action", "rsc", "next-router-state-tree", "content-type")}}
            try:
                if rt == "script":
                    for m in API_RE.finditer(r.text()):
                        api_hits.setdefault(m.group(1), r.url)
                elif rt in ("fetch", "xhr", "document") and ("json" in ct or "x-component" in ct or "text" in ct):
                    body = r.text()
                    e["body_len"] = len(body)
                    e["body_head"] = body[:3000]
                    tc, recs = extract_payload(body)
                    if recs:
                        e["has_records"] = len(recs)
                        e["first_record"] = recs[0]
            except Exception as ex:
                e["body_err"] = str(ex)[:200]
            log.append(e)

        page.on("response", on_resp)

        # 1) 第 1 頁
        page.goto(a.url, wait_until="domcontentloaded", timeout=60000)
        settle(page, 1500)
        tc, recs = records_from_page(page)
        report["page1"] = {"totalCount": tc, "n_records": len(recs), "first": recs[0] if recs else None,
                           "keys": sorted(recs[0].keys()) if recs else None}
        (out / "page1_records.json").write_text(json.dumps(recs, ensure_ascii=False, indent=1), encoding="utf-8")
        title1 = first_row_title(page)

        # 2) 點「下一頁」：看網址、請求
        mark = len(log)
        url0 = page.url
        nxt = page.locator(NEXT_SEL)
        if nxt.count():
            nxt.first.click()
            settle(page, 2000)
            new = log[mark:]
            report["next_click"] = {
                "url_before": url0, "url_after": page.url,
                "first_title_changed": first_row_title(page) != title1,
                "requests": [{k: v for k, v in x.items() if k not in ("body_head",)} for x in new
                             if x["type"] in ("fetch", "xhr", "document")],
                "records_from_html_after_click": len(records_from_page(page)[1]),
            }
            (out / "page2.html").write_text(page.content(), encoding="utf-8")
        else:
            report["next_click"] = "找不到 " + NEXT_SEL

        # 3) 試網址參數
        report["url_params"] = {}
        for prm in ("page", "p", "pageIndex", "currentPage"):
            u = f"{a.url}?{prm}=3"
            page.goto(u, wait_until="domcontentloaded", timeout=60000)
            settle(page, 800)
            _, r3 = records_from_page(page)
            report["url_params"][prm] = {"changed": bool(r3) and bool(recs) and r3[0]["id"] != recs[0]["id"],
                                         "url_after": page.url}
            time.sleep(1)

        save_partial(out, report, log)

        # 4) 點第一個 PDF 按鈕：看彈出視窗 / 下載 / 請求
        #    彈出分頁可能「收到附件 → 轉成下載 → 自行關閉」，所以從建立起就記錄它經過的網址，
        #    並在彈出分頁上監聽 download；之後不再對可能已關閉的分頁做任何等待。
        pdf_info = {}
        try:
            page.goto(a.url, wait_until="domcontentloaded", timeout=60000)
            settle(page, 1000)
            btn = page.locator(PDF_SEL).first
            if btn.count():
                row_title = btn.get_attribute("title")
                mark = len(log)
                popup_urls, downloads, closed = [], [], []

                def on_popup(pg):
                    popup_urls.append(pg.url)
                    pg.on("framenavigated", lambda f: popup_urls.append(f.url) if f == pg.main_frame else None)
                    pg.on("download", lambda d: downloads.append(d))
                    pg.on("response", on_resp)
                    pg.on("close", lambda _p: closed.append(True))

                ctx.on("page", on_popup)
                page.on("download", lambda d: downloads.append(d))
                btn.click()
                page.wait_for_timeout(8000)
                pdf_info = {
                    "button_title": row_title,
                    "popup_urls": [u for u in dict.fromkeys(popup_urls) if u],
                    "popup_closed_itself": bool(closed),
                    "download_urls": [d.url for d in downloads],
                    "download_names": [d.suggested_filename for d in downloads],
                    "requests": [{k: v for k, v in x.items() if k not in ("body_head",)} for x in log[mark:]],
                }
                ids = [r["id"] for r in recs]
                all_urls = " ".join(pdf_info["popup_urls"] + pdf_info["download_urls"] +
                                    [x["url"] + " " + x.get("post", "") for x in log[mark:]])
                pdf_info["record_ids_seen_in_urls"] = [i for i in ids if i.lower() in all_urls.lower()]
                for d in downloads:
                    try:
                        d.save_as(out / ("sample_" + (d.suggested_filename or "report.pdf")))
                        pdf_info.setdefault("saved", []).append(d.suggested_filename)
                    except Exception as ex:
                        pdf_info.setdefault("save_errors", []).append(str(ex)[:200])
                # 若彈出分頁停在一般網址（沒轉下載），用同一個 session 直接抓抓看
                for u in pdf_info["popup_urls"]:
                    if not u.startswith("http") or u in pdf_info["download_urls"]:
                        continue
                    try:
                        resp = ctx.request.get(u, timeout=60000)
                        b = resp.body()
                        pdf_info.setdefault("popup_fetch", []).append(
                            {"url": u, "status": resp.status, "ct": resp.headers.get("content-type"),
                             "content_disposition": resp.headers.get("content-disposition"),
                             "is_pdf": b[:4] == b"%PDF", "bytes": len(b)})
                        if b[:4] == b"%PDF":
                            (out / "sample_popup.pdf").write_bytes(b)
                    except Exception as ex:
                        pdf_info.setdefault("popup_fetch", []).append({"url": u, "error": str(ex)[:200]})
            else:
                pdf_info = {"error": "第 1 頁找不到 " + PDF_SEL}
        except Exception as ex:
            pdf_info["stage_error"] = repr(ex)[:500]
        report["pdf_click"] = pdf_info
        report["api_paths_in_js"] = api_hits
        browser.close()

    (out / "network_log.json").write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "discover_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    brief = {k: report[k] for k in ("page1",)}
    brief["next_click_url_after"] = report["next_click"]["url_after"] if isinstance(report["next_click"], dict) else report["next_click"]
    brief["url_params"] = report["url_params"]
    brief["pdf_popup_urls"] = pdf_info.get("popup_urls")
    brief["pdf_download_urls"] = pdf_info.get("download_urls")
    brief["pdf_popup_closed_itself"] = pdf_info.get("popup_closed_itself")
    brief["pdf_saved"] = pdf_info.get("saved")
    brief["pdf_stage_error"] = pdf_info.get("stage_error")
    brief["pdf_ids_in_urls"] = pdf_info.get("record_ids_seen_in_urls")
    brief["api_paths_in_js"] = sorted(api_hits)
    print(json.dumps(brief, ensure_ascii=False, indent=1))
    print(f"\n完整結果在 {out}/ ，請 git add 後推上 repo。")


# --------------------------------------------------------------------------- crawl
def cmd_crawl(a):
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    state_f = out.with_name(out.stem + ".state.json")
    seen = set()
    if a.resume and out.exists():
        for line in out.read_text(encoding="utf-8").splitlines():
            if line.strip():
                seen.add(json.loads(line)["id"])
    start = json.loads(state_f.read_text(encoding="utf-8"))["next_page"] if (a.resume and state_f.exists()) else 1
    print(f"已有 {len(seen)} 筆；從第 {start} 頁開始")

    with sync_playwright() as p:
        browser, ctx = launch(p, a)
        page = ctx.new_page()
        captured: list[str] = []

        def on_resp(r):
            if r.request.resource_type in ("fetch", "xhr"):
                ct = r.headers.get("content-type", "")
                if "x-component" in ct or "json" in ct:
                    try:
                        captured.append(r.text())
                    except Exception:
                        pass

        page.on("response", on_resp)
        page.goto(a.url, wait_until="domcontentloaded", timeout=60000)
        settle(page, 1200)
        total, recs = records_from_page(page)
        if not recs:
            sys.exit("第 1 頁找不到 RSC 資料；請跑 discover 並把 data/discover 推上來。")
        n_pages = -(-total // len(recs)) if total else None
        print(f"totalCount={total}，每頁 {len(recs)} 筆，約 {n_pages} 頁")

        pageno, prev_ids, n_new = 1, None, 0
        with out.open("a", encoding="utf-8") as fh:
            while True:
                ids = [r["id"] for r in recs]
                if ids == prev_ids:
                    print(f"第 {pageno} 頁資料未改變，停止（可能已到最後一頁或換頁失敗）。")
                    break
                prev_ids = ids
                if pageno >= start:
                    for r in recs:
                        if r["id"] in seen:
                            continue
                        seen.add(r["id"])
                        row = {k: r.get(k) for k in FIELDS}
                        row.update({k: v for k, v in r.items() if k not in FIELDS})  # 保留未預期的新欄位
                        row["_page"] = pageno
                        row["_scraped_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
                        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                        n_new += 1
                    fh.flush()
                    state_f.write_text(json.dumps({"next_page": pageno + 1}), encoding="utf-8")
                    if pageno % 10 == 0 or pageno == start:
                        print(f"第 {pageno}/{n_pages} 頁，新增累計 {n_new}，總計 {len(seen)}")
                if a.max_pages and pageno - start + 1 >= a.max_pages:
                    break
                nxt = page.locator(NEXT_SEL)
                if not nxt.count() or nxt.first.is_disabled():
                    print("已無下一頁。")
                    break
                captured.clear()
                old_title = first_row_title(page)
                nxt.first.click()
                # 等表格換內容
                for _ in range(60):
                    page.wait_for_timeout(250)
                    if first_row_title(page) != old_title:
                        break
                page.wait_for_timeout(300)
                pageno += 1
                # 優先用換頁時抓到的 RSC/JSON 回應，其次重新解析 HTML
                recs = []
                for body in reversed(captured):
                    _, recs = extract_payload(body)
                    if recs:
                        break
                if not recs:
                    _, recs = records_from_page(page)
                if not recs:
                    print(f"第 {pageno} 頁解析不到資料；改存 DOM 表格無 id，停止。請回報。")
                    (out.parent / f"fail_page{pageno}.html").write_text(page.content(), encoding="utf-8")
                    break
                if pageno >= start:
                    time.sleep(a.delay)
        browser.close()
    print(f"完成：新增 {n_new} 筆 → {out}")


# --------------------------------------------------------------------------- pdfs
def cmd_pdfs(a):
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    recs = [json.loads(l) for l in Path(a.records).read_text(encoding="utf-8").splitlines() if l.strip()]
    today = date.today()

    def public(r):
        try:
            return date(*map(int, (r.get("publishDate") or "9999/1/1").split("/"))) <= today
        except ValueError:
            return False

    todo = [r for r in recs if public(r)]
    print(f"{len(recs)} 筆，其中已公開 {len(todo)} 筆")
    log = out / "_download_log.jsonl"
    with sync_playwright() as p:
        browser, ctx = launch(p, a)
        with log.open("a", encoding="utf-8") as fh:
            for i, r in enumerate(todo, 1):
                dest = out / f"{r['projectYear']}_{r['id']}.pdf"
                if dest.exists() and dest.stat().st_size > 0:
                    continue
                url = a.template.format(**r)
                try:
                    resp = ctx.request.get(url, timeout=120000)
                    b = resp.body()
                    ok = resp.ok and b[:4] == b"%PDF"
                    if ok:
                        dest.write_bytes(b)
                    fh.write(json.dumps({"id": r["id"], "url": url, "status": resp.status, "is_pdf": b[:4] == b"%PDF",
                                         "bytes": len(b)}) + "\n")
                    if i % 20 == 0 or not ok:
                        print(f"[{i}/{len(todo)}] {dest.name} {resp.status} {'OK' if ok else '非PDF'}")
                except Exception as e:
                    fh.write(json.dumps({"id": r["id"], "url": url, "error": str(e)[:300]}) + "\n")
                time.sleep(a.delay)
        browser.close()


def main():
    for _s in (sys.stdout, sys.stderr):  # Windows cp950 主控台：無法顯示的字元改成 ?
        _s.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = argparse.ArgumentParser(add_help=False)
    c.add_argument("--url", default=BASE)
    c.add_argument("--headed", action="store_true")
    c.add_argument("--channel", choices=["msedge", "chrome"])
    c.add_argument("--executable")
    s = sub.add_parser("discover", parents=[c]); s.add_argument("--out", default="data/discover")
    s.set_defaults(func=cmd_discover)
    s = sub.add_parser("crawl", parents=[c])
    s.add_argument("--out", default="data/records.jsonl")
    s.add_argument("--max-pages", type=int, default=0)
    s.add_argument("--delay", type=float, default=1.5)
    s.add_argument("--resume", action="store_true")
    s.set_defaults(func=cmd_crawl)
    s = sub.add_parser("pdfs", parents=[c])
    s.add_argument("--records", default="data/records.jsonl")
    s.add_argument("--out", default="data/pdfs")
    s.add_argument("--template", required=True, help="PDF 網址樣板，可用 {id} {projectYear} 等欄位")
    s.add_argument("--delay", type=float, default=2.0)
    s.set_defaults(func=cmd_pdfs)
    a = ap.parse_args()
    a.func(a)


if __name__ == "__main__":
    main()
