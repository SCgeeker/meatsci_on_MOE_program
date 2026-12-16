# 研究計畫草案：教學實踐研究計畫成果的後設科學評估

> 狀態：v0.1 草案（2026-12-16）。資料尚未取得；網站 `tpr.moe.edu.tw` 僅能從台灣網路連線。

## 1. 研究問題

| # | 問題 | 主要資料 |
|---|------|----------|
| RQ1 | **設計—模型符合度**：量化成果報告所選的統計模型，是否符合其研究設計（基線處理、分析單位、交互作用、多重比較）？ | 成果報告全文 + 人工編碼 |
| RQ2 | **報告透明度**：樣本數、效果量、信賴區間、前提檢定、事前登錄的報告比例？ | 同上 |
| RQ3 | **發表情形**：計畫結束後 N 年內有無發表？發表與否是否與 RQ1/RQ2 的品質指標相關？ | 自陳發表 + 外部資料庫 |
| RQ4 | **趨勢與異質性**：以上指標隨年度、學門、學校類型的變化。 | 計畫基本資料 |

RQ1 是本計畫的核心。教學實踐研究最常見的量化設計是「原班級、兩組、前後測」準實驗。這種設計對模型有幾個明確要求，也因此有幾個典型錯誤（見 `codebook/design_model_fit.yaml` 的 R1–R7）：

- **R2 顯著性差異謬誤**：實驗組成對 t 顯著、控制組不顯著，就推論教學有效。正確做法是檢定 組別×時間 交互作用（Gelman & Stern, 2006）。
- **R1 忽略基線**：只比較兩組後測。
- **R4 分析單位錯置**：以班級分派，卻以學生為單位分析，又未用多層次模型。若每組只有一班，處理效果與班級效果在設計上就無法分離，這是設計層次的限制，換模型也救不回來。
- **R5 單組前後測寫成因果結論**：設計本身沒有反事實比較。

## 2. 資料取得（爬蟲策略）

依網頁上的兩個線索，「PDF 下載欄」與「頁數選擇鈕」，策略分三步，全部實作於 `scraper/tpr_crawl.py`：

1. **探勘 (probe)**：用真瀏覽器 (Playwright) 開頁面，記錄所有背景請求，並試點一次「下一頁」，判斷分頁機制：
   - 網址改變（例如 `?page=2`）→ 直接以網址跳頁，可中斷續傳。
   - 背景 AJAX/JSON 請求 → **最佳情況**：直接呼叫 JSON API，欄位通常比畫面完整，可能包含計畫編號、學門、年度、學校。
   - 都沒有 → 前端分頁，用點擊模式。
2. **清單 (list)**：逐頁擷取每列的所有欄位與連結，存成 JSONL（每列附頁碼與擷取時間）。若 PDF 欄是 JS 按鈕而非連結，加 `--download` 逐列點擊下載。
3. **下載 (pdfs)**：依清單批次下載，驗證檔頭 `%PDF`，可續傳並留有下載紀錄。

禮貌原則：預設每頁、每檔間隔 2 秒；先讀 robots.txt 與網站使用條款；在非尖峰時段執行。

> 已用本機模擬網站測試四種情境（AJAX 分頁、隱藏 JSON API、PDF 直接連結、PDF 為 JS 按鈕），四種都能正確運作。實際網站的 selector 可能需要依 probe 的結果微調。

**預估規模**：計畫自 2018 年開辦，每年核定上千件，PDF 總量可能上萬份、數 GB。**原始 PDF 不放進 git**（見 `.gitignore`），另存雲端硬碟或機構儲存空間，repo 只保留清單、雜湊值與編碼結果。

## 3. 從 PDF 到編碼

```
PDF ──pdfplumber──▶ 文字 ──prescreen_reports.py──▶ 量化與否 + 線索計數 + 候選旗標 (R1–R7)
                                                         │
                     抽樣（依學門×年度分層）◀────────────┘
                                │
                    兩位編碼員獨立編碼（manual_coding 欄位）
                                │
                Krippendorff's α → 討論定案 → 分析資料集
```

- 預篩只用來**分流與抽樣**，不當作結果。`likely_scanned=True` 的檔案需先 OCR（例如 `ocrmypdf -l chi_tra`）。
- 先試編約 40 份，修訂編碼本 (v0.2) 後再正式編碼。可用預篩的旗標命中率作為效標，檢查編碼本的敏感度。
- 若要用 LLM 輔助編碼，應視為第三位編碼員，並報告它與人工編碼的一致性。不可取代人工。

## 4. 發表情形連結

`linkage/pub_lookup.py`：
- **自陳發表**（主要來源）：從報告的「成果發表」段落抽出條目。教學實踐成果多發表於中文期刊與研討會，國際資料庫覆蓋率低。
- **OpenAlex**：以計畫名稱關鍵詞＋年度區間查候選文獻，附標題相似度，再由人工確認。
- **待評估**：華藝 Airiti、國圖臺灣期刊論文索引、《教學實踐與創新》期刊目錄。這些來源多半沒有公開 API。

需人工確認的情況：同名同姓、計畫題目與論文題目不同、研討會論文後來轉成期刊論文。

## 5. 分析計畫：multiverse ＋ Bayesian workflow

這個後設研究本身也有許多分析者自由度，所以把這些選擇攤開，做 multiverse（Steegen et al., 2016）或 specification curve（Simonsohn et al., 2020）分析：

| 決策點 | 選項 |
|---|---|
| 「量化報告」的定義 | 有推論統計 / 含僅描述統計 |
| 符合度的二元化 | fit = 2 / fit ≥ 1 / 使用有序變項 |
| 規則集版本 | 編碼本 v0.1 / v0.2 |
| 編碼來源 | 人工定案 / 預篩旗標（敏感度分析） |
| 發表時間窗 | 計畫後 2 / 3 / 4 年 |
| 發表連結門檻 | 只算自陳 / 自陳 + 外部確認 / 標題相似度 > .5 |
| 掃描檔處理 | 排除 / OCR 後納入 |

主模型採用 Bayesian 階層模型（例如以 brms 實作）：
- RQ1：`fit ~ year + school_type + (1 | discipline)`，有序 logit（cumulative）。
- RQ3：`published ~ fit + transparency + year + (1 | discipline)`，logit。
- 依 Bayesian workflow（Gelman et al., 2020，arXiv 預印本）進行：先驗預測檢查 → 擬合 → 後驗預測檢查 → 模型比較（LOO）。最後把每個 multiverse 宇宙的後驗估計畫成 specification curve。

## 6. 倫理與呈現

- 資料雖然公開，但牽涉個別計畫主持人。結果以**整體與分組層次**呈現，不點名個別計畫。若需舉例，改寫成不可識別的形式。
- 目的在於**改善計畫審查與方法支援**（例如提供統計諮詢、設計檢核表），而非評斷個人。
- 事前登錄：編碼本 v0.2 與本分析計畫定稿後，在 OSF 登錄，再開始正式編碼。

## 參考文獻

- Gelman, A., & Stern, H. (2006). The difference between "significant" and "not significant" is not itself statistically significant. *The American Statistician, 60*(4), 328–331. https://doi.org/10.1198/000313006X152649
- Gelman, A., Vehtari, A., Simpson, D., Margossian, C. C., Carpenter, B., Yao, Y., Kennedy, L., Gabry, J., Bürkner, P.-C., & Modrák, M. (2020). *Bayesian workflow* [Preprint]. arXiv:2011.01808.（Scite 查無此預印本紀錄，引用前請自行核對。）
- Simonsohn, U., Simmons, J. P., & Nelson, L. D. (2020). Specification curve analysis. *Nature Human Behaviour, 4*, 1208–1214. https://doi.org/10.1038/s41562-020-0912-z
- Steegen, S., Tuerlinckx, F., Gelman, A., & Vanpaemel, W. (2016). Increasing transparency through a multiverse analysis. *Perspectives on Psychological Science, 11*(5), 702–712. https://doi.org/10.1177/1745691616658637
