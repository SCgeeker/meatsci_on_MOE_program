# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 專案目的

教育部「教學實踐研究計畫」成果報告（`tpr.moe.edu.tw`）的後設科學評估。核心問題（RQ1）：量化成果所選的統計模型是否符合其研究設計；另評估報告透明度（RQ2）、後續發表（RQ3）與趨勢（RQ4）。研究問題、編碼流程、multiverse／Bayesian 分析計畫以 `docs/research_plan.md` 為準。

## 指令

網站只能從台灣網路連線。爬蟲用 Playwright；加 `--channel msedge` 可用系統 Edge，免裝 Chromium。

```bash
uv sync

# 清單 → data/records.jsonl（已有資料時必須加 --resume）
uv run python scraper/tpr_site.py crawl --channel msedge --resume

# 篩選研究取向 → data/screen.jsonl（重跑自動接續，失敗的會重試）
uv run python scraper/tpr_site.py abstracts --channel msedge --limit 20 --dump-text 5   # 試跑
uv run python scraper/tpr_site.py abstracts --channel msedge [--years 107]

# 改了關鍵詞後重新分類，不必重新下載
uv run python analysis/method_screen.py --reclassify data/screen.jsonl --out data/method_screen.csv

# 對本機 PDF/TXT 單獨測試（可給單一檔案）
uv run python analysis/method_screen.py data/text_samples --out data/screen_local.jsonl

# 全文預篩：設計／模型／報告線索與 R1–R7 候選旗標
uv run python analysis/prescreen_reports.py data/pdfs --out data/prescreen.csv

# 發表連結
uv run python linkage/pub_lookup.py selfreport data/pdfs --out data/selfreported_pubs.csv
uv run python linkage/pub_lookup.py openalex data/projects.csv --out data/openalex_candidates.csv
```

目前沒有測試、lint 或 build 設定。

## 架構

```
tpr_site.py crawl ─▶ records.jsonl ─▶ tpr_site.py abstracts ─▶ screen.jsonl ─▶ method_screen.py --reclassify ─▶ method_screen.csv
                                              └▶ data/pdfs/（預設只存 inferential、unclear）
                                                     ├▶ prescreen_reports.py ─▶ prescreen.csv ─▶ 分層抽樣、人工編碼
                                                     └▶ pub_lookup.py selfreport
```

- **正式爬蟲是 `scraper/tpr_site.py`**。`tpr_crawl.py` 是已完成任務的通用探勘工具；README 前段的 `probe`／`list`／`pdfs` 步驟屬於舊流程。
- **網站機制**：清單資料嵌在 Next.js 的 RSC payload（`self.__next_f.push`），以 `?page=N` 分頁。PDF 要先 POST GUID 到 `/heeact/api/Report/DownloadReportFile` 取得路徑，再 GET 並轉址。只處理 `publishDate` 已過的報告。探勘證據在 `data/discover/`。
- **`codebook/design_model_fit.yaml` 是所有關鍵詞與規則的單一來源**，兩支分析程式都讀它，但使用不同區塊：
  - `method_screen`、`design_guess` → `method_screen.py`。`design_guess` 依序比對，第一個命中者勝出，順序有意義。
  - `*_cues`、`mismatch_rules` → `prescreen_reports.py`。規則的 `when` 只能用線索名稱、`is_quantitative`、`and/or/not` 與括號；拼錯的名稱會被靜默當成 False。
  - `manual_coding` 定義人工編碼欄位，程式不讀取。
- **「量化」有兩套定義**：`method_screen.py` 的 `quant_level` 看標題、摘要、方法段落與全文統計量字串數；`prescreen_reports.py` 的 `is_quantitative` 看全文模型關鍵詞。兩者不可互換。
- 模組間靠 `sys.path.insert` 引用：`tpr_site.py abstracts` 匯入 `method_screen`，`pub_lookup.py selfreport` 匯入 `prescreen_reports`。

## 容易出錯之處

- `--reclassify` 只重跑 `classify()`，用的是 JSONL 內已存的段落與 `n_stat_strings`。若改的是 `method_screen.py` 的擷取規則（封面、摘要、方法段落、`STAT_RE`），必須重新擷取。`abstracts` 會略過輸出檔中已完成的 id，要重抓須換 `--out` 或移走舊檔。
- 現行標籤是 `inferential / descriptive / qualitative / unclear`，另記 `has_qual`。既有的 `data/screen.jsonl`（17 筆，皆為 114 年度試跑）仍是舊標籤 `mixed`／`quantitative`，分析前要先 `--reclassify`；`data/abstracts.jsonl` 是更早的試跑，沒有 `method_text`。
- 114 年度格式沒有摘要，研究取向靠「研究設計與方法」段落判斷。AI 使用聲明的範本含「統計分析」等詞，必須排除在分類文字之外。
- PDF 文字常含 CJK 相容表意字，比對前要先 NFKC 正規化。`method_screen.py` 有做，`prescreen_reports.py` 沒有，後者可能漏掉關鍵詞。
- 輸出 CSV 用 `utf-8-sig`，JSONL 用 `utf-8`。

## 研究規範

- 關鍵詞命中與 R1–R7 旗標只供分流與抽樣，**不是編碼結果**。最終分析用兩位編碼員的人工編碼（Krippendorff's α）；LLM 只能當第三位編碼員，不可取代人工。
- 修改關鍵詞或規則時，在編碼本的 `changelog` 記錄；規則版本是 multiverse 的一個維度。
- 編碼本 v0.2 與分析計畫定稿並在 OSF 登錄後，才開始正式編碼。
- 結果只以整體或分組層次呈現，不點名個別計畫或主持人。
- 爬蟲保留預設的請求間隔。
- 原始 PDF 不進 git（`.gitignore` 排除 `data/pdfs/`、`data/pdfs_*/`、`*.pdf`）。`data/` 的其他檔案**沒有**被排除，README 寫的「`data/` 不進 git」與實際不符：`records.jsonl`、`screen.jsonl` 等已在版本控制中，且含主持人姓名。新增或更新 `data/` 檔案前，先向使用者確認是否要提交。
- 分支上的 `data/records.jsonl` 只有試抓的 30 筆；完整清單是 11,872 筆。執行 checkout、restore、stash、pull 或 merge 前，先確認不會蓋掉本機的完整版。
