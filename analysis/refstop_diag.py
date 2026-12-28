"""「參考資料」小標題提早結束搜尋的診斷（docs/holdout_recommendations.md 第 3 節）。

method_screen 0.1.1 從方法段落起點往後找第一個參考文獻類標題，在那裡停止搜尋統計用語。
若成果章節附的教案或附件有「參考資料」小標，搜尋會提早結束，後面的統計結果被漏掉。
本程式只讀取凍結的 method_screen 函式，不改變任何標籤；每份報告記錄：

  refstop_heading      0.1.1 停止搜尋的那一行標題（沒有則為 None）
  refstop_is_ziliao    該標題是否為「參考資料」
  refstop_later_ref    之後是否還有參考文獻類標題
  refstop_later_stats  停止處到「第一個非參考資料標題（都是參考資料則取最後一個）」之間的統計量字串數
  refstop_at_risk      三者都成立（是「參考資料」、後面另有標題、中間有統計量字串）

用法（對本機 PDF/TXT；可給單一檔案）：
  uv run python analysis/refstop_diag.py data/pdfs_holdout --out data/holdout_refstop.csv
"""
import argparse
import csv
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import method_screen as ms  # noqa: E402

DIAG_VERSION = "2"
ZILIAO = "參考資料"
FIELDS = ["refstop_heading", "refstop_is_ziliao", "refstop_later_ref", "refstop_later_stats",
          "refstop_at_risk", "refstop_diag_version"]


def refstop_diag(text: str) -> dict:
    out = dict(refstop_heading=None, refstop_is_ziliao=False, refstop_later_ref=False,
               refstop_later_stats=0, refstop_at_risk=False, refstop_diag_version=DIAG_VERSION)
    body = ms.body_text(ms.nfkc(text))
    loc = ms.locate_method(body)
    if loc:  # 起點的決定方式與 ms.analysis_region 相同
        after = loc["end"]
    else:
        r = ms._find_heading(ms.RESULT_HEAD, body, 0, skip_toc=True)
        after = r.start() if r else 0
    ref = ms._find_heading(ms.REF_HEAD, body, after, skip_toc=True)
    if not ref:
        return out
    head = ms._line_at(body, ref.start())
    # 之後的參考文獻類標題：取第一個不是「參考資料」者（真正的參考文獻）；都是「參考資料」就取最後一個。
    # 教案可能有好幾份，各帶一個「參考資料」小標，所以不能只看下一個標題。
    later, pos = [], ref.end()
    while m := ms._find_heading(ms.REF_HEAD, body, pos, skip_toc=True):
        later.append(m)
        if not re.search(ZILIAO, ms._line_at(body, m.start())):
            break
        pos = m.end()
    nxt = later[-1] if later else None
    n = len(ms.STAT_RE.findall(ms.squash(body[ref.end(): nxt.start()]))) if nxt else 0
    is_ziliao = bool(re.search(ZILIAO, head))
    out.update(refstop_heading=head, refstop_is_ziliao=is_ziliao, refstop_later_ref=bool(nxt),
               refstop_later_stats=n, refstop_at_risk=is_ziliao and bool(nxt) and n > 0)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", help="PDF/TXT 檔或資料夾")
    ap.add_argument("--out", required=True, help="輸出 CSV（utf-8-sig）")
    a = ap.parse_args()
    src = Path(a.src)
    files = [src] if src.is_file() else sorted(p for p in src.iterdir() if p.suffix.lower() in (".pdf", ".txt"))
    rows = []
    for f in files:
        try:
            text = f.read_text(encoding="utf-8") if f.suffix.lower() == ".txt" else ms.pdf_text(f)[0]
            rows.append({"file": f.name, **refstop_diag(text), "error": ""})
        except Exception as e:
            rows.append({"file": f.name, "error": str(e)[:200]})
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, ["file", *FIELDS, "error"])
        w.writeheader()
        w.writerows(rows)
    n = len(rows)
    print(f"{n} 份；停在「參考資料」{sum(bool(r.get('refstop_is_ziliao')) for r in rows)}；"
          f"at-risk {sum(bool(r.get('refstop_at_risk')) for r in rows)}；錯誤 {sum(bool(r['error']) for r in rows)} → {a.out}")


if __name__ == "__main__":
    main()
