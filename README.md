# meatsci_on_MOE_program

教育部「教學實踐研究計畫」成果報告的後設科學評估。核心問題是：量化成果所選的統計模型，與其研究設計是否相符？另外也評估報告透明度與後續發表情形。

完整研究問題、編碼流程與 multiverse / Bayesian 分析計畫見 [`docs/research_plan.md`](docs/research_plan.md)。

## 結構

| 路徑 | 用途 |
|---|---|
| `scraper/tpr_site.py` | **本站專用爬蟲**（discover → crawl → pdfs）：解析 Next.js 內嵌資料，含計畫 GUID、學門細類、學校類型、公開日期 |
| `scraper/tpr_crawl.py` | 通用探勘工具（probe），已完成任務 |
| `analysis/method_screen.py` | 擷取封面、方法段落與統計用語，初判研究取向 |
| `analysis/holdout_sample.py` | 規則凍結後抽保留樣本，供人工盲評估計漏判與誤判（步驟見檔頭） |
| `analysis/holdout_score.py` | 保留樣本計分（作法於揭盲前訂定）；結果見 `docs/holdout_results.md` |
| `tests/` | 測試：`uv run pytest` |
| `analysis/prescreen_reports.py` | PDF 抽文字、標記設計/模型/報告線索與候選不符旗標 |
| `codebook/design_model_fit.yaml` | 關鍵字、不符規則 R1–R7、人工編碼欄位 |
| `linkage/pub_lookup.py` | 自陳發表擷取、OpenAlex 候選文獻查詢 |
| `data/` | 本機資料（不進 git） |

## 在自己的電腦執行（需台灣網路）

```bash
# 用 uv（建議）：依 pyproject.toml / uv.lock 建立 .venv 並安裝套件
uv sync
uv run playwright install chromium          # 下載 Playwright 用的瀏覽器（一次即可；務必加 uv run）
#   或略過下載，改用系統 Edge：所有爬蟲指令加 --channel msedge
# 以下指令都在前面加 uv run，例如：uv run python scraper/tpr_crawl.py probe
# （不用 uv：python -m venv .venv、pip install -r requirements.txt、playwright install chromium）

# 1) 探勘網站結構 → 看 data/probe/summary.json 與終端機印出的建議策略
uv run python scraper/tpr_crawl.py probe --out data/probe

# 2) 先試抓 3 頁
uv run python scraper/tpr_crawl.py list --out data/listing.jsonl --max-pages 3
#    若 probe 顯示分頁會改網址：加 --page-param page（可 --resume 續傳）
#    若 PDF 欄是按鈕不是連結：加 --download

# 3) 下載 PDF
uv run python scraper/tpr_crawl.py pdfs --listing data/listing.jsonl --out data/pdfs

# 4) 預篩
uv run python analysis/prescreen_reports.py data/pdfs --out data/prescreen.csv

# 5) 自陳發表
uv run python linkage/pub_lookup.py selfreport data/pdfs --out data/selfreported_pubs.csv
```

### 專用爬蟲（探勘後的正式流程）

```bash
uv run python scraper/tpr_site.py crawl --channel msedge --max-pages 3   # 試抓 3 頁
uv run python scraper/tpr_site.py crawl --channel msedge --resume        # 全部 1188 頁，可中斷續傳
uv run python scraper/tpr_site.py abstracts --channel msedge --limit 20 --dump-text 5  # 試 20 份，存 5 份全文供校準
uv run python scraper/tpr_site.py abstracts --channel msedge            # 全部（可中斷，重跑自動接續）→ data/screen.jsonl
uv run python analysis/method_screen.py --reclassify data/screen.jsonl --out data/method_screen.csv
uv run python scraper/tpr_site.py pdfs  --channel msedge --limit 5       # （需要全部 PDF 時才用）
uv run python scraper/tpr_site.py pdfs  --channel msedge --years 107     # 依年度分批下載
```

- 清單：直接 GET `?page=N`，資料取自頁面內嵌的 RSC payload → `data/records.jsonl`
- PDF：官方 API `POST /heeact/api/Report/DownloadReportFile` → 轉址到實際檔案；
  `data/pdfs/_download_log.jsonl` 記錄每份的最終網址與**上傳日期**
- 只下載 `publishDate` 已過的報告（延後公開者略過）
- `abstracts`：PDF 只在記憶體中解析（pypdfium2，NFKC 正規化），抽出
  封面欄位（核定編號 `MOE-114-TPRGE-1052-006Y1`、繳交日期、公開方式、協同主持人、AI 倫理聲明勾選）、
  摘要（舊格式才有；114 年度格式無摘要）與「研究設計與方法」段落，依 `codebook` 的
  `method_screen` 關鍵詞分類（`screen_source` 記錄依據）：
  `method_label` = inferential（有統計檢定）/ descriptive（只有問卷、平均數）/ qualitative / unclear，
  另記 `has_qual`（幾乎都量質並用）與 `design_guess`（單組前後測、兩組、跨學期比較…，僅供初判）。
  預設只把 inferential、unclear 的 PDF 存到 `data/pdfs/`（`--no-pdf` 則全不存）。
  改了關鍵詞表後用 `method_screen.py --reclassify` 重新分類，不必重新下載。

（舊）**請先把 `data/probe/` 的結果（summary.json、requests.json、xhr/、page1.png）提交或傳上來**，用來確認實際網站的結構，必要時調整 selector 或改走 JSON API。
