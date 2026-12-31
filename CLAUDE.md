# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 專案目的

教育部「教學實踐研究計畫」成果報告（`tpr.moe.edu.tw`）的後設科學評估。唯一的研究問題（2026-12-29 PI 決定）：成果報告使用推論統計的痕跡，如何隨年度與學門改變？這些改變較符合「研究問題需要」還是「社群期望」？現行設計見 `docs/research_plan.md` 的「現行設計」一節；該檔其餘章節中的 RQ1–RQ3 是舊設計，只留作紀錄。

## 指令

網站只能從台灣網路連線。爬蟲用 Playwright；加 `--channel msedge` 可用系統 Edge，免裝 Chromium。

```bash
uv sync

# 清單 → data/records.jsonl（已有資料時必須加 --resume）
uv run python scraper/tpr_site.py crawl --channel msedge --resume

# 篩選研究取向（重跑自動接續，失敗的會重試）。預設輸出 data/screen.jsonl 是舊版結果，程式會拒絕續傳，須另指定 --out
uv run python scraper/tpr_site.py abstracts --channel msedge --out data/screen_v011.jsonl [--years 107] [--limit 20]

# 正式全量（2026-12-28 起於 office 執行）：保存全部類別的 PDF，每份記錄 sha256、fetched_at 與 refstop_* 診斷
uv run python scraper/tpr_site.py abstracts --channel msedge --out data/screen_v011.jsonl --pdf-dir data/pdfs_v011 --keep inferential,descriptive,qualitative,unclear

# 「參考資料」小標題提早結束搜尋的 at-risk 診斷（不改標籤）；對本機 PDF
uv run python analysis/refstop_diag.py data/pdfs_v011 --out data/refstop.csv

# 改了編碼本關鍵詞後重新分類，不必重新下載
uv run python analysis/method_screen.py --reclassify data/screen_v011.jsonl --out data/method_screen_v011.csv

# 對本機 PDF/TXT 單獨測試（可給單一檔案）
uv run python analysis/method_screen.py data/text_samples --out data/screen_local.jsonl

# 全文預篩：設計／模型／報告線索與 R1–R7 候選旗標
uv run python analysis/prescreen_reports.py data/pdfs --out data/prescreen.csv

# 發表連結
uv run python linkage/pub_lookup.py selfreport data/pdfs --out data/selfreported_pubs.csv
uv run python linkage/pub_lookup.py openalex data/projects.csv --out data/openalex_candidates.csv

# 測試（不連網，也不讀 data/）
uv run pytest
uv run pytest tests/test_method_screen.py::test_submit_date      # 單一測試
uv run pytest -k "toc"                                           # 依名稱篩選
```

沒有 lint 或 build 設定。保留樣本的 `pool` → `abstracts` → `draw` 三步指令見 `analysis/holdout_sample.py` 檔頭。

## 架構

```
tpr_site.py crawl ─▶ records.jsonl ─▶ tpr_site.py abstracts ─▶ 篩選結果 .jsonl ─▶ method_screen.py --reclassify ─▶ .csv
                                              └▶ data/pdfs/（預設只存 inferential、unclear）
                                                     ├▶ prescreen_reports.py ─▶ prescreen.csv ─▶ 分層抽樣、人工編碼
                                                     └▶ pub_lookup.py selfreport
```

- **正式爬蟲是 `scraper/tpr_site.py`**。`tpr_crawl.py` 是已完成任務的通用探勘工具；README 前段的 `probe`／`list`／`pdfs` 步驟屬於舊流程。
- **網站機制**：清單資料嵌在 Next.js 的 RSC payload（`self.__next_f.push`），以 `?page=N` 分頁。PDF 要先 POST GUID 到 `/heeact/api/Report/DownloadReportFile` 取得路徑，再 GET 並轉址。只處理 `publishDate` 已過的報告。探勘證據在 `data/discover/`（repo 只留去識別的兩個 JSON）。
- **`codebook/design_model_fit.yaml` 是所有關鍵詞與規則的單一來源**，兩支分析程式都讀它，但使用不同區塊：
  - `method_screen`、`stat_tests`、`body_screen`、`design_guess` → `method_screen.py`。`stat_tests` 是檢定名稱的共用清單，載入時併入 `method_screen.quant_inferential` 與 `body_screen.strict`，新增檢定名稱只改這裡。`design_guess` 依序比對，第一個命中者勝出，順序有意義。
  - `*_cues`、`mismatch_rules` → `prescreen_reports.py`。規則的 `when` 只能用線索名稱、`is_quantitative`、`and/or/not` 與括號；拼錯的名稱會被靜默當成 False。
  - `manual_coding` 定義人工編碼欄位，程式不讀取。
- **`method_screen.py` 判定推論統計的依據**記在 `inferential_basis`，命中任一項即為 inferential：`method`（標題、摘要、方法段落）、`stat_string`（2 個以上統計量字串）、`body_strict`（寫明檢定、p 值或效果量）、`body_weak`（只寫「顯著差異」之類）。後三項只看「方法段落起點至參考文獻」，以排除文獻探討引述的結果。
- **「量化」有兩套定義**：上述 `quant_level` 與 `prescreen_reports.py` 的 `is_quantitative`（看全文模型關鍵詞）不可互換。
- 模組間靠 `sys.path.insert` 引用：`tpr_site.py abstracts` 匯入 `method_screen`，`pub_lookup.py selfreport` 匯入 `prescreen_reports`。

## 容易出錯之處

- `--reclassify` 只重跑 `classify()`，用的是 JSONL 內已存的段落、`stat_snippets` 與 `n_stat_strings`。若改的是擷取規則，必須更新 `EXTRACT_VERSION`，並用新的 `--out` 重新擷取；`abstracts` 遇到不同版本的輸出檔會停止。
- 現行標籤是 `inferential / descriptive / qualitative / unclear`，另記 `has_qual`。本機的 `data/screen.jsonl` 與 `data/abstracts.jsonl`（不在 repo）是 0.1.1 之前的 17 份 114 年度試跑，沒有 `stat_snippets`；對它們 `--reclassify` 會漏判只在成果段落寫到檢定的報告。
- `method_suspect=True` 表示段落過長、停在參考文獻或找不到起訖標題，擷取結果要人工檢視。
- Python 的 `\b` 在中文旁不成立（中文字屬於 `\w`），正規表達式改用 `(?<![A-Za-z])` 這類邊界。
- 114 年度格式沒有摘要，研究取向靠「研究設計與方法」段落判斷。AI 使用聲明的範本含「統計分析」等詞，必須排除在分類文字之外。
- PDF 文字常含 CJK 相容表意字，比對前要先 NFKC 正規化。`method_screen.py` 有做，`prescreen_reports.py` 沒有，後者可能漏掉關鍵詞。
- 輸出 CSV 用 `utf-8-sig`，JSONL 用 `utf-8`。

## 規則凍結與保留樣本

- 擷取與分類規則 0.1.1 凍結於 commit `8e5bddf`（`method_screen.py`、編碼本）。保留樣本判讀並分析完成前不要修改；看過結果後若再改規則，須另抽新樣本。
- 保留樣本 60 份（非 inferential 40、inferential 20）由 PI 本人依原始 PDF 盲評，判準見 `docs/holdout_coding.md`。**判讀完成前，不要打開 `data/holdout_key.csv`，也不要向 PI 透露個別報告的程式標籤或分層。**
- 推算整體比率必須用 `holdout_key.csv` 的 `weight` 加權。
- 修規則時用過的 107–113 年度 56 份與 114 年度試跑報告，不能用來報告準確率。

## 研究規範

- 關鍵詞命中與 R1–R7 旗標只供分流與抽樣，**不是編碼結果**。正式編碼由三到四個 AI 模型各自獨立編碼 600 份，PI 先盲編 150 份，再檢核其餘 450 份的焦點主張與主要指標（2026-12-29 PI 決定）。未經 PI 檢核的模型答案不可當作定案，模型之間一致也不當作正確的證據。
- 測試、正式編碼與分析都在 office 執行。報告只有在去識別並通過人工檢查後，才能送到 TAIWAN AI RAP 或 Gemini；目前沒有同意送到其他服務。
- 工作階段不要開啟含姓名或報告原文的去識別中間檔（輸出資料夾的 `local/`）、`data/symbol_items.jsonl`、`data/symbol_audit_*`，也不要開啟 `data/*_key.csv`。需要抽看時由 PI 親自進行，工作階段只回報程式印出的份數。
- 登錄前不要產生或公開**由編碼資料分析出的**痕跡指標年度或學門結果。編碼前的整體描述統計（例如篩選規則或符號式擷取的年度彙總）是否不在此限，**待 PI 確認**（2026-12-31 本機工作階段轉述，尚無 PI 原話）；確認前不要再產生或公開新的這類年度或學門結果。已公開的須註明是否經人工抽查，並在登錄時列為已看過的資料。
- 修改關鍵詞或規則時，在編碼本的 `changelog` 記錄；規則版本是 multiverse 的一個維度。
- 編碼本 v0.2 與分析計畫定稿並在 OSF 登錄後，才開始正式編碼。
- 結果只以整體或分組層次呈現，不點名個別計畫或主持人。
- 爬蟲保留預設的請求間隔。
- 原始 PDF 不進 git（`.gitignore` 排除 `data/pdfs/`、`data/pdfs_*/`、`*.pdf`），保留樣本的 `data/holdout_*` 也已排除。報告 PDF 只存在 office，不同步到 laptop，GitHub 也不備份（2026-12-29 PI 決定）。`samples/holdout60/` 的 60 份 PDF 曾於 2026-12-17 作為例外推上 GitHub，已於 2026-12-29 移出版本控制並從歷史清除，只留 `manifest.csv` 與說明；程式標籤與 PI 的個別判讀不可推上去。同日 laptop 同步永久刪除了 office 的這 60 份，PI 決定不復原；其他測試用 PDF 資料夾（`data/pdfs`、`pdfs_format_pilot`、`pdfs_holdout`、`pdfs_holdout_blind`、`text_format_pilot`）也已刪除，每個檔案的 sha256 與在 `pdfs_v011` 對應的檔名記在 `data/removed_test_folders_20261229.csv`，370 份 PDF 都在 `pdfs_v011` 有相同的一份。`holdout_review.py` 與 `holdout_sample.py draw` 需要的盲評 PDF 資料夾已不存在。含主持人姓名或報告全文的 `records.jsonl`、`screen.jsonl`、`abstracts.jsonl`、`method_screen*.csv`、`text_samples/` 與網頁擷取檔，已於 2026-12-29 依 PI 要求移出版本控制並加入 `.gitignore`，只留本機（見 `docs/personal_data_removal.md`）；不可用 `git add -f` 加回。新增或更新 `data/` 檔案前，先向使用者確認是否要提交。commit 時要逐檔指定，不要用 `git add -A` 或 `git add data`。
- 完整清單 `data/records.jsonl`（11,872 筆）只在本機。2026-12-29 git 歷史已改寫，舊副本不可直接 pull、merge 或 push，否則會把含姓名的舊歷史帶回 repo，也可能刪掉本機完整版；先依 `docs/personal_data_removal.md` 對齊。
