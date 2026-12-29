#!/usr/bin/env python3
"""
tpr.moe.edu.tw 成果報告專用爬蟲（依 2026-12 探勘結果撰寫）

網站結構（見 data/probe/）：
  * Next.js（App Router）。清單資料以 RSC payload 嵌在 HTML 的 self.__next_f.push(...) 中，
    每筆含 id(GUID)、projectYear、domainName、schoolType、publishDate… 比畫面表格完整。
  * 分頁：網址參數 ?page=N 有效（伺服器端渲染）→ crawl 直接逐頁 GET。
  * PDF：POST /heeact/api/Report/DownloadReportFile（body = "GUID"）取得
    /heeact/api/Report/ReportFile/GUID，再轉址到實際 PDF。未公開者 publishDate 在未來。

子命令：
  discover  深入探勘（只需跑一次）：換頁時的請求、?page=N 是否有效、點 PDF 後的網址/請求、
            JS 中出現的 /heeact/api/ 端點。結果存 data/discover/（含主持人姓名，不可推上 repo）。
  crawl     逐頁擷取結構化清單 → data/records.jsonl（可 --resume）
  pdfs      依 records.jsonl 經官方 API 下載已公開的 PDF（可 --years / --limit）
  abstracts 抽封面欄位＋方法段落，判斷量化/質性；預設只保留量化、混合、無法判斷者的 PDF

用法：
  uv run python scraper/tpr_site.py discover --channel msedge
  uv run python scraper/tpr_site.py crawl --channel msedge --max-pages 3
  uv run python scraper/tpr_site.py crawl --channel msedge --resume
  uv run python scraper/tpr_site.py pdfs --channel msedge --limit 5         # 先試 5 份
  uv run python scraper/tpr_site.py pdfs --channel msedge --years 107,108
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlparse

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


def read_jsonl(p: Path) -> list[dict]:
    """只以 \\n 分行：str.splitlines() 也會在 U+2028、U+0085 斷行，把一筆切成兩行。"""
    return [json.loads(l) for l in p.read_text(encoding="utf-8").split("\n") if l.strip()]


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
        if b < 0 or b - k > 20:  # data 不是陣列（例如 API 回傳字串）
            continue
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
    print(f"\n完整結果在 {out}/（含主持人姓名，不可推上 repo）")


# --------------------------------------------------------------------------- crawl
def fetch_page(ctx, page_fallback, url: str, n: int, tries: int = 4):
    """以 HTTP 取 ?page=n 的 HTML（伺服器端渲染已含 RSC 資料）；失敗時退回瀏覽器開頁。"""
    u = f"{url}?page={n}"
    for t in range(tries):
        try:
            r = ctx.request.get(u, timeout=60000)
            if r.ok:
                total, recs = extract_payload(rsc_text_from_html(r.text()))
                if recs:
                    return total, recs
        except Exception:
            pass
        time.sleep(2 ** t)
    page_fallback.goto(u, wait_until="domcontentloaded", timeout=60000)
    settle(page_fallback, 1000)
    return records_from_page(page_fallback)


def cmd_crawl(a):
    """分頁網址 ?page=N 有效（discover 2026-12 確認），故直接逐頁 GET，可任意續傳。"""
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    prev = read_jsonl(out) if out.exists() else []
    seen, done_pages = {r["id"] for r in prev}, {r["_page"] for r in prev}
    if seen and not a.resume:
        sys.exit(f"{out} 已有 {len(seen)} 筆；要接續請加 --resume，要重抓請先刪除該檔。")

    with sync_playwright() as p:
        browser, ctx = launch(p, a)
        page = ctx.new_page()
        total, recs = fetch_page(ctx, page, a.url, 1)
        if not recs:
            sys.exit("第 1 頁找不到 RSC 資料。")
        per = len(recs)
        n_pages = -(-total // per)
        last = min(n_pages, a.start + a.max_pages - 1) if a.max_pages else n_pages
        print(f"totalCount={total}，每頁 {per} 筆，共 {n_pages} 頁；本次抓第 {a.start}–{last} 頁"
              f"（已完成 {len(done_pages)} 頁，已有 {len(seen)} 筆）")
        n_new, empty = 0, []
        with out.open("a", encoding="utf-8") as fh:
            for n in range(a.start, last + 1):
                if n in done_pages:
                    continue
                if n > 1 or not recs:
                    _, recs = fetch_page(ctx, page, a.url, n)
                    time.sleep(a.delay)
                if not recs:
                    empty.append(n)
                    print(f"第 {n} 頁取不到資料，略過（稍後可再 --resume）")
                    continue
                for r in recs:
                    dup = r["id"] in seen
                    seen.add(r["id"])
                    row = {k: r.get(k) for k in FIELDS}
                    row.update({k: v for k, v in r.items() if k not in FIELDS})  # 保留未預期的新欄位
                    row.update(_page=n, _dup=dup, _scraped_at=time.strftime("%Y-%m-%dT%H:%M:%S"))
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                    n_new += 1
                fh.flush()
                if n % 20 == 0 or n == last:
                    print(f"第 {n}/{last} 頁，本次新增 {n_new} 列，不重複計畫 {len(seen)}")
        browser.close()
    print(f"完成：本次新增 {n_new} 列 → {out}；不重複計畫 {len(seen)} / totalCount {total}")
    if empty:
        print("取不到的頁：", empty)
    if last == n_pages and len(seen) != total:
        print("※ 筆數與 totalCount 不符：可能是抓取期間網站資料更新造成分頁位移，"
              "請 --resume 補抓，或依 _dup 欄檢查重複。")


# --------------------------------------------------------------------------- pdfs
UPLOAD_DATE_RE = re.compile(r"/achievementFile_report/(\d{8})/")


def load_todo(a) -> tuple[list[dict], list[dict]]:
    recs, ids = [], set()
    for r in read_jsonl(Path(a.records)):
        if r["id"] not in ids:
            ids.add(r["id"])
            recs.append(r)
    today = date.today()

    def public(r):
        try:
            return date(*map(int, (r.get("publishDate") or "9999/1/1").split("/"))) <= today
        except ValueError:
            return False

    todo = [r for r in recs if public(r)]
    if a.years:
        ys = {int(y) for y in a.years.split(",")}
        todo = [r for r in todo if int(r.get("projectYear") or 0) in ys]
    return recs, todo


def fetch_pdf(ctx, origin: str, r: dict, template: str | None) -> tuple[bytes | None, dict]:
    """網站流程（discover 2026-12 確認）：
       POST /heeact/api/Report/DownloadReportFile  body = "GUID"（JSON 字串）
         → {"rtnCode":"0000","data":"/heeact/api/Report/ReportFile/GUID"}
       GET  該路徑 → 轉址到 /TPRBackend/upload/achievementFile_report/YYYYMMDD/<hash>/<hash>.pdf
    """
    entry = {"id": r["id"], "projectYear": r.get("projectYear")}
    try:
        if template:
            path = template.format(**r)
        else:
            j = ctx.request.post(origin + "/heeact/api/Report/DownloadReportFile", data=json.dumps(r["id"]),
                                 headers={"Content-Type": "application/json"}, timeout=60000).json()
            entry["rtnCode"] = j.get("rtnCode")
            path = j.get("data") if j.get("rtnCode") == "0000" else None
        if not path:
            entry["error"] = "API 未回傳檔案路徑"
            return None, entry
        resp = ctx.request.get(path if path.startswith("http") else origin + path, timeout=180000)
        b = resp.body()
        entry.update(status=resp.status, final_url=resp.url, bytes=len(b), is_pdf=b[:4] == b"%PDF")
        m = UPLOAD_DATE_RE.search(resp.url)
        entry["upload_date"] = m.group(1) if m else None
        return (b if resp.ok and b[:4] == b"%PDF" else None), entry
    except Exception as e:
        entry["error"] = str(e)[:300]
        return None, entry


def origin_of(url: str) -> str:
    u0 = urlparse(url)
    return f"{u0.scheme}://{u0.netloc}"


def cmd_pdfs(a):
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    recs, todo = load_todo(a)
    if a.limit:
        todo = todo[: a.limit]
    print(f"{len(recs)} 個計畫；已公開且本次要下載 {len(todo)} 份")
    origin = origin_of(a.url)
    with sync_playwright() as p:
        browser, ctx = launch(p, a)
        with (out / "_download_log.jsonl").open("a", encoding="utf-8") as fh:
            for i, r in enumerate(todo, 1):
                dest = out / f"{r['projectYear']}_{r['id']}.pdf"
                if dest.exists() and dest.stat().st_size > 0:
                    continue
                b, entry = fetch_pdf(ctx, origin, r, a.template)
                if b:
                    dest.write_bytes(b)
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
                fh.flush()
                if i % 20 == 0 or not b:
                    print(f"[{i}/{len(todo)}] {dest.name} {'OK' if b else entry}")
                time.sleep(a.delay)
        browser.close()


def cmd_abstracts(a):
    """下載 PDF 到記憶體 → 抽計畫編號、中英文摘要、關鍵詞 → 以標題＋摘要判斷研究取向。
       只有 --keep 指定的類別才把 PDF 存到硬碟（供後續全文的設計—模型編碼）。"""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
    from method_screen import pdf_text, extract_report, classify, load_cues, stale_versions, EXTRACT_VERSION
    from refstop_diag import refstop_diag

    cues = load_cues()
    keep = set() if a.no_pdf or (a.keep or "").strip().lower() in ("", "none") else \
        {x.strip() for x in a.keep.split(",") if x.strip()}
    bad = keep - {"inferential", "descriptive", "qualitative", "unclear"}
    if bad:
        sys.exit(f"--keep 只能是 inferential,descriptive,qualitative,unclear 或 none；收到 {sorted(bad)}")
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    pdf_dir = Path(a.pdf_dir)
    if keep:
        pdf_dir.mkdir(parents=True, exist_ok=True)
    prev = read_jsonl(out) if out.exists() else []
    done = {j["id"] for j in prev if not j.get("error")}  # 失敗的下次重試
    if stale := stale_versions(prev):
        sys.exit(f"{out} 含舊版擷取結果 {sorted(map(str, stale))}，目前規則為 {EXTRACT_VERSION}；"
                 "請換 --out 或移走舊檔，避免新舊規則混在同一檔。")
    recs, todo = load_todo(a)
    todo = [r for r in todo if r["id"] not in done]
    if a.limit:
        todo = todo[: a.limit]
    print(f"{len(recs)} 個計畫；已完成 {len(done)}；本次處理 {len(todo)} 份；保留 PDF 類別：{sorted(keep) or '無'}")
    origin = origin_of(a.url)
    from collections import Counter
    tally = Counter()
    dumped = 0
    with sync_playwright() as p:
        browser, ctx = launch(p, a)
        with out.open("a", encoding="utf-8") as fh:
            for i, r in enumerate(todo, 1):
                b, entry = fetch_pdf(ctx, origin, r, a.template)
                row = {k: r.get(k) for k in FIELDS}
                row.update({k: v for k, v in entry.items() if k not in ("id", "projectYear")})
                if b:
                    # 報告可能被抽換：記錄下載時間與檔案雜湊值（docs/report_template_notes.md）
                    row.update(sha256=hashlib.sha256(b).hexdigest(),
                               fetched_at=datetime.now().astimezone().isoformat(timespec="seconds"))
                    try:
                        text, n_pages = pdf_text(b, a.max_pages)
                        rep = extract_report(text)
                        row.update(refstop_diag(text))
                        row.update(n_pages=n_pages, text_chars=len(text),
                                   likely_scanned=len(text.strip()) < 200 * max(1, min(n_pages, 3)), **rep)
                        row.update(classify(r.get("projectName", ""), rep, cues))
                        if a.dump_text and dumped < a.dump_text:
                            tdir = Path(a.text_dir)
                            tdir.mkdir(parents=True, exist_ok=True)
                            (tdir / f"{r['projectYear']}_{r['id']}.txt").write_text(text, encoding="utf-8")
                            dumped += 1
                        if row["method_label"] in keep:
                            fn = pdf_dir / f"{r['projectYear']}_{r['id']}.pdf"
                            fn.write_bytes(b)
                            row["pdf_saved"] = fn.name
                    except Exception as e:
                        row["error"] = f"parse: {str(e)[:250]}"
                elif not row.get("error"):
                    row["error"] = "非 PDF 或下載失敗"
                tally[row.get("method_label", "error")] += 1
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                fh.flush()
                if i % 25 == 0 or i == len(todo):
                    print(f"[{i}/{len(todo)}] {dict(tally)}")
                time.sleep(a.delay)
        browser.close()
    print("完成 →", out)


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
    s.add_argument("--start", type=int, default=1, help="起始頁")
    s.add_argument("--max-pages", type=int, default=0, help="本次最多抓幾頁；0 = 到最後")
    s.add_argument("--delay", type=float, default=1.0)
    s.add_argument("--resume", action="store_true", help="接續既有 records.jsonl，略過已完成的頁")
    s.set_defaults(func=cmd_crawl)
    s = sub.add_parser("pdfs", parents=[c])
    s.add_argument("--records", default="data/records.jsonl")
    s.add_argument("--out", default="data/pdfs")
    s.add_argument("--template", help="（選用）略過 API，直接用網址樣板，例如 /heeact/api/Report/ReportFile/{id}")
    s.add_argument("--years", help="只下載這些計畫年度，例如 107,108")
    s.add_argument("--limit", type=int, default=0, help="最多下載幾份（試跑用）")
    s.add_argument("--delay", type=float, default=2.0)
    s.set_defaults(func=cmd_pdfs)
    s = sub.add_parser("abstracts", parents=[c],
                       help="抽封面欄位、摘要、研究方法段落並判斷研究取向（PDF 不落地，除非 --keep）")
    s.add_argument("--records", default="data/records.jsonl")
    s.add_argument("--out", default="data/screen.jsonl")
    s.add_argument("--dump-text", type=int, default=0, help="把前 N 份的全文存成 txt（校準擷取規則用）")
    s.add_argument("--text-dir", default="data/text_samples")
    s.add_argument("--keep", nargs="?", const="none", default="inferential,unclear",
                   help="這些類別的 PDF 存到 --pdf-dir（逗號分隔）；none 或只寫 --keep 則都不存")
    s.add_argument("--no-pdf", action="store_true", help="不存任何 PDF（同 --keep none）")
    s.add_argument("--pdf-dir", default="data/pdfs")
    s.add_argument("--max-pages", type=int, default=0, help="只讀前幾頁；0 = 全部（方法段落通常在第 5–12 頁）")
    s.add_argument("--template")
    s.add_argument("--years")
    s.add_argument("--limit", type=int, default=0)
    s.add_argument("--delay", type=float, default=1.5)
    s.set_defaults(func=cmd_abstracts)
    a = ap.parse_args()
    a.func(a)


if __name__ == "__main__":
    main()
