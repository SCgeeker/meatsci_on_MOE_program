#!/usr/bin/env python3
"""
教學實踐研究計畫成果報告爬蟲 (tpr.moe.edu.tw/zh/result/report)

需在可連上 tpr.moe.edu.tw 的電腦（台灣 IP）執行。

三個子命令，依序使用：

  probe  探勘網頁結構：存下 HTML、截圖、所有 XHR/fetch 請求（找隱藏 API）、
         表格欄位、候選分頁按鈕與 PDF 連結，並印出建議的爬取策略。
  list   逐頁讀取成果清單（點「下一頁」或改網址頁碼參數），每列存成一行 JSONL。
         可加 --download 在讀清單時順便下載 PDF（適用 PDF 是 JS 按鈕而非直接連結）。
  pdfs   依 listing.jsonl 中的 PDF 網址批次下載（可中斷續傳）。

用法範例：
  python scraper/tpr_crawl.py probe --out data/probe
  python scraper/tpr_crawl.py list  --out data/listing.jsonl --max-pages 3      # 先試 3 頁
  python scraper/tpr_crawl.py list  --out data/listing.jsonl                    # 全部
  python scraper/tpr_crawl.py pdfs  --listing data/listing.jsonl --out data/pdfs

若 probe 顯示網站背後有 JSON API，優先直接呼叫 API（更快、更穩、欄位更完整），
把 probe/xhr/ 下的檔案交給分析者即可改寫。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse, parse_qs, urlencode, urlunparse

from playwright.sync_api import sync_playwright, Page, TimeoutError as PWTimeout

DEFAULT_URL = "https://tpr.moe.edu.tw/zh/result/report"
UA = "Mozilla/5.0 (research crawler for meta-science study; polite, rate-limited)"

# 計畫編號常見格式，例如 PHE1080123、PBM1100045（P + 學門代碼 + 年度 + 流水號）
PROJECT_ID_RE = re.compile(r"\bP[A-Z]{1,4}\d{7}\b")
PDF_HINT_RE = re.compile(r"(\.pdf\b|download|下載|pdf)", re.I)
NEXT_TEXT_RE = re.compile(r"^\s*(下一頁|下頁|next|›|»|>|＞)\s*$", re.I)

NEXT_SELECTORS = [
    "a[rel=next]", "button[aria-label*=next i]", "a[aria-label*=next i]",
    "li.next > a", "li.next > button", ".pagination .next", ".page-next",
    "button.btn-next", "a.next",
]
ROW_SELECTORS = ["table tbody tr", "[role=row]", ".list-item", ".card", "ul.result li"]


# --------------------------------------------------------------------------- utils
def launch(p, headed: bool, executable: str | None, channel: str | None = None):
    kw = {"headless": not headed}
    if executable:
        kw["executable_path"] = executable
    elif channel:  # 使用系統已安裝的瀏覽器：msedge（Windows 內建）或 chrome
        kw["channel"] = channel
    browser = p.chromium.launch(**kw)
    ctx = browser.new_context(user_agent=UA, accept_downloads=True, locale="zh-TW")
    return browser, ctx


def settle(page: Page, ms: int = 800):
    try:
        page.wait_for_load_state("networkidle", timeout=15000)
    except PWTimeout:
        pass
    page.wait_for_timeout(ms)


def pick_row_selector(page: Page, forced: str | None) -> str | None:
    if forced:
        return forced
    best, best_n = None, 0
    for sel in ROW_SELECTORS:
        n = page.locator(sel).count()
        if n > best_n:
            best, best_n = sel, n
    return best if best_n >= 2 else None


def find_next(page: Page, forced: str | None):
    """回傳可點的「下一頁」元素；若已到最後一頁（停用）回傳 None。"""
    cands = []
    if forced:
        cands.append(page.locator(forced).first)
    for sel in NEXT_SELECTORS:
        cands.append(page.locator(sel).first)
    for el in page.locator("a, button").all():
        try:
            if NEXT_TEXT_RE.match(el.inner_text(timeout=500) or ""):
                cands.append(el)
        except Exception:
            continue
    for el in cands:
        try:
            if el.count() == 0 or not el.is_visible():
                continue
            cls = (el.get_attribute("class") or "") + " " + (
                el.evaluate("e => e.parentElement ? e.parentElement.className : ''") or "")
            if el.is_disabled() or re.search(r"\bdisabled\b", cls) or \
               el.get_attribute("aria-disabled") == "true":
                return None
            return el
        except Exception:
            continue
    return None


def extract_rows(page: Page, row_sel: str) -> list[dict]:
    headers = [h.strip() for h in page.locator("table thead th").all_inner_texts()]
    rows = []
    for i, r in enumerate(page.locator(row_sel).all()):
        cells = [c.strip() for c in r.locator("td, [role=cell]").all_inner_texts()]
        if not cells:
            cells = [r.inner_text().strip()]
        links = []
        for a in r.locator("a, button").all():
            href = a.get_attribute("href")
            links.append({
                "text": (a.inner_text() or "").strip(),
                "href": urljoin(page.url, href) if href and not href.startswith("javascript") else None,
                "title": a.get_attribute("title"),
                "onclick": a.get_attribute("onclick"),
            })
        pdf_links = [l for l in links if PDF_HINT_RE.search(" ".join(
            str(v) for v in l.values() if v))]
        rec = {
            "row_index": i,
            "cells": dict(zip(headers, cells)) if headers and len(headers) == len(cells) else cells,
            "links": links,
            "pdf_url": next((l["href"] for l in pdf_links if l["href"]), None),
            "pdf_is_button": bool(pdf_links) and not any(l["href"] for l in pdf_links),
        }
        m = PROJECT_ID_RE.search(" ".join(cells))
        rec["project_id"] = m.group(0) if m else None
        rows.append(rec)
    return rows


def row_signature(rows: list[dict]) -> str:
    return hashlib.md5(json.dumps(rows[:3], ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def safe_name(rec: dict, url: str | None) -> str:
    if rec.get("project_id"):
        return rec["project_id"] + ".pdf"
    key = url or json.dumps(rec.get("cells"), ensure_ascii=False)
    return hashlib.sha1(key.encode()).hexdigest()[:16] + ".pdf"


def with_page_param(url: str, param: str, n: int) -> str:
    u = urlparse(url)
    q = parse_qs(u.query)
    q[param] = [str(n)]
    return urlunparse(u._replace(query=urlencode(q, doseq=True)))


# --------------------------------------------------------------------------- probe
def cmd_probe(a):
    out = Path(a.out)
    (out / "xhr").mkdir(parents=True, exist_ok=True)
    reqs = []

    with sync_playwright() as p:
        browser, ctx = launch(p, a.headed, a.executable, a.channel)
        page = ctx.new_page()

        def on_response(resp):
            rt = resp.request.resource_type
            ct = resp.headers.get("content-type", "")
            entry = {"url": resp.url, "method": resp.request.method, "status": resp.status,
                     "type": rt, "content_type": ct, "post_data": resp.request.post_data}
            reqs.append(entry)
            if rt in ("xhr", "fetch") and "json" in ct:
                try:
                    body = resp.json()
                    fn = hashlib.md5(resp.url.encode()).hexdigest()[:10] + ".json"
                    (out / "xhr" / fn).write_text(encoding="utf-8", data=json.dumps(
                        {"request": entry, "body": body}, ensure_ascii=False, indent=1))
                    entry["saved_as"] = fn
                except Exception:
                    pass

        page.on("response", on_response)
        page.goto(a.url, wait_until="domcontentloaded", timeout=60000)
        settle(page, 2000)

        (out / "page1.html").write_text(encoding="utf-8", data=page.content())
        page.screenshot(path=str(out / "page1.png"), full_page=True)

        anchors = page.eval_on_selector_all(
            "a, button",
            "els => els.map(e => ({tag: e.tagName, text: (e.innerText||'').trim().slice(0,60),"
            " href: e.getAttribute('href'), cls: e.className, onclick: e.getAttribute('onclick')}))")
        (out / "anchors.json").write_text(encoding="utf-8", data=json.dumps(anchors, ensure_ascii=False, indent=1))

        row_sel = pick_row_selector(page, a.row_selector)
        rows = extract_rows(page, row_sel) if row_sel else []
        headers = page.locator("table thead th").all_inner_texts()
        nxt = find_next(page, a.next_selector)
        page_nums = [x for x in anchors if re.fullmatch(r"\d{1,4}", x["text"] or "")]

        # 試點下一頁，觀察是改網址、還是 AJAX
        before_url, before_n = page.url, len(reqs)
        paging = "unknown"
        if nxt:
            nxt.click()
            settle(page, 1500)
            new_xhr = [r for r in reqs[before_n:] if r["type"] in ("xhr", "fetch")]
            if page.url != before_url:
                paging = f"URL 改變: {before_url} -> {page.url}"
            elif new_xhr:
                paging = "AJAX: " + "; ".join(f"{r['method']} {r['url']}" for r in new_xhr[:5])
            else:
                paging = "前端分頁（無新請求，資料可能已整包載入）"
            (out / "page2.html").write_text(encoding="utf-8", data=page.content())

        browser.close()

    (out / "requests.json").write_text(encoding="utf-8", data=json.dumps(reqs, ensure_ascii=False, indent=1))
    (out / "rows_sample.json").write_text(encoding="utf-8", data=json.dumps(rows[:10], ensure_ascii=False, indent=1))

    json_apis = sorted({r["url"].split("?")[0] for r in reqs if r.get("saved_as")})
    summary = {
        "url": a.url,
        "table_headers": headers,
        "row_selector": row_sel,
        "rows_on_page1": len(rows),
        "rows_with_pdf_url": sum(1 for r in rows if r["pdf_url"]),
        "rows_with_pdf_button_only": sum(1 for r in rows if r["pdf_is_button"]),
        "project_ids_detected": sum(1 for r in rows if r["project_id"]),
        "next_button_found": bool(nxt),
        "numbered_page_buttons": [x["text"] for x in page_nums][:30],
        "max_page_number_visible": max([int(x["text"]) for x in page_nums], default=None),
        "paging_mechanism": paging,
        "json_api_endpoints": json_apis,
    }
    (out / "summary.json").write_text(encoding="utf-8", data=json.dumps(summary, ensure_ascii=False, indent=1))
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    print("\n建議策略：")
    if json_apis:
        print(" * 偵測到 JSON API → 優先直接呼叫 API（看 probe/xhr/*.json 的請求參數與分頁欄位）。")
    if paging.startswith("URL"):
        print(" * 分頁會改網址 → list 子命令加 --page-param <參數名> 直接跳頁，可續傳。")
    elif paging.startswith("AJAX") or paging.startswith("前端"):
        print(" * 分頁靠 JS → list 子命令用點擊「下一頁」模式（預設）。")
    if summary["rows_with_pdf_button_only"]:
        print(" * PDF 是按鈕而非連結 → list 加 --download 在逐頁時點擊下載。")
    elif summary["rows_with_pdf_url"]:
        print(" * PDF 有直接網址 → 先 list，再用 pdfs 子命令批次下載。")
    if not rows:
        print(" * 沒偵測到列，請看 page1.png / page1.html，用 --row-selector 指定。")


# --------------------------------------------------------------------------- list
def cmd_list(a):
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    pdf_dir = Path(a.pdf_dir)
    if a.download:
        pdf_dir.mkdir(parents=True, exist_ok=True)
    state_f = out.with_suffix(".state.json")
    start = json.loads(state_f.read_text(encoding="utf-8"))["next_page"] if (a.resume and state_f.exists()) else 1
    if start > 1 and not a.page_param:
        print(f"[續傳] 點擊模式需從第 1 頁點到第 {start} 頁（跳過寫入）。")

    with sync_playwright() as p:
        browser, ctx = launch(p, a.headed, a.executable, a.channel)
        page = ctx.new_page()
        url = with_page_param(a.url, a.page_param, start) if a.page_param else a.url
        page.goto(url, wait_until="domcontentloaded", timeout=60000)
        settle(page)
        row_sel = pick_row_selector(page, a.row_selector)
        if not row_sel:
            sys.exit("找不到清單列；先跑 probe，再用 --row-selector 指定。")

        pageno = start if a.page_param else 1
        last_sig, n_written = None, 0
        with out.open("a", encoding="utf-8") as fh:
            while True:
                rows = extract_rows(page, row_sel)
                sig = row_signature(rows)
                if not rows or sig == last_sig:
                    print(f"第 {pageno} 頁沒有新資料，停止。")
                    break
                last_sig = sig
                if pageno >= start:
                    for r in rows:
                        r.update(page=pageno, list_url=page.url,
                                 scraped_at=time.strftime("%Y-%m-%dT%H:%M:%S"))
                        if a.download and r["pdf_is_button"]:
                            r["pdf_file"] = click_download(page, row_sel, r, pdf_dir)
                        fh.write(json.dumps(r, ensure_ascii=False) + "\n")
                        n_written += 1
                    fh.flush()
                    state_f.write_text(encoding="utf-8", data=json.dumps({"next_page": pageno + 1}))
                    print(f"第 {pageno} 頁：{len(rows)} 列（累計 {n_written}）")
                if a.max_pages and pageno - start + 1 >= a.max_pages:
                    break
                time.sleep(a.delay)
                pageno += 1
                if a.page_param:
                    page.goto(with_page_param(a.url, a.page_param, pageno),
                              wait_until="domcontentloaded", timeout=60000)
                else:
                    nxt = find_next(page, a.next_selector)
                    if not nxt:
                        print("已無下一頁。")
                        break
                    nxt.click()
                settle(page)
        browser.close()
    print(f"完成，寫入 {n_written} 列 → {out}")


def click_download(page: Page, row_sel: str, rec: dict, pdf_dir: Path) -> str | None:
    row = page.locator(row_sel).nth(rec["row_index"])
    btn = None
    for el in row.locator("a, button").all():
        blob = " ".join(filter(None, [el.inner_text(), el.get_attribute("title"),
                                      el.get_attribute("onclick")]))
        if PDF_HINT_RE.search(blob):
            btn = el
            break
    if btn is None:
        return None
    dest = pdf_dir / safe_name(rec, None)
    if dest.exists():
        return str(dest)
    try:
        with page.expect_download(timeout=60000) as dl:
            btn.click()
        dl.value.save_as(dest)
        return str(dest)
    except Exception as e:
        print("  下載失敗:", e)
        return None


# --------------------------------------------------------------------------- pdfs
def cmd_pdfs(a):
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    recs = [json.loads(l) for l in Path(a.listing).read_text(encoding="utf-8").splitlines() if l.strip()]
    todo = [r for r in recs if r.get("pdf_url")]
    log = out / "_download_log.jsonl"
    print(f"{len(todo)} 筆有 PDF 網址")
    with sync_playwright() as p:
        browser, ctx = launch(p, False, a.executable, a.channel)
        with log.open("a", encoding="utf-8") as fh:
            for i, r in enumerate(todo, 1):
                dest = out / safe_name(r, r["pdf_url"])
                if dest.exists() and dest.stat().st_size > 0:
                    continue
                try:
                    resp = ctx.request.get(r["pdf_url"], timeout=120000)
                    body = resp.body()
                    ok = resp.ok and body[:4] == b"%PDF"
                    if ok:
                        dest.write_bytes(body)
                    fh.write(json.dumps({"url": r["pdf_url"], "file": dest.name, "status": resp.status,
                                         "is_pdf": body[:4] == b"%PDF", "bytes": len(body)}) + "\n")
                    print(f"[{i}/{len(todo)}] {dest.name} {resp.status} {'OK' if ok else '非PDF'}")
                except Exception as e:
                    fh.write(json.dumps({"url": r["pdf_url"], "error": str(e)}) + "\n")
                    print(f"[{i}/{len(todo)}] 失敗 {e}")
                time.sleep(a.delay)
        browser.close()


# --------------------------------------------------------------------------- main
def main():
    for _s in (sys.stdout, sys.stderr):  # Windows cp950 主控台：無法顯示的字元改成 ?
        _s.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--url", default=DEFAULT_URL)
    common.add_argument("--headed", action="store_true", help="顯示瀏覽器視窗（除錯用）")
    common.add_argument("--executable", help="指定 Chromium 路徑（通常不需要）")
    common.add_argument("--channel", choices=["msedge", "chrome"],
                        help="改用系統已安裝的 Edge/Chrome，免執行 playwright install")
    common.add_argument("--row-selector", help="清單列的 CSS selector（自動偵測失敗時使用）")
    common.add_argument("--next-selector", help="「下一頁」按鈕的 CSS selector")

    s = sub.add_parser("probe", parents=[common]); s.add_argument("--out", default="data/probe")
    s.set_defaults(func=cmd_probe)

    s = sub.add_parser("list", parents=[common])
    s.add_argument("--out", default="data/listing.jsonl")
    s.add_argument("--max-pages", type=int, default=0, help="0 = 全部")
    s.add_argument("--delay", type=float, default=2.0, help="每頁間隔秒數（請保持禮貌）")
    s.add_argument("--page-param", help="若分頁會改網址，填網址中的頁碼參數名，例如 page")
    s.add_argument("--resume", action="store_true", help="從上次中斷處繼續")
    s.add_argument("--download", action="store_true", help="逐頁時點擊 PDF 按鈕下載")
    s.add_argument("--pdf-dir", default="data/pdfs")
    s.set_defaults(func=cmd_list)

    s = sub.add_parser("pdfs", parents=[common])
    s.add_argument("--listing", default="data/listing.jsonl")
    s.add_argument("--out", default="data/pdfs")
    s.add_argument("--delay", type=float, default=2.0)
    s.set_defaults(func=cmd_pdfs)

    a = ap.parse_args()
    a.func(a)


if __name__ == "__main__":
    main()
