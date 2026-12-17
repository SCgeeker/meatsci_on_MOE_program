# 保留樣本判讀說明

用途：估計 `method_screen.py` 篩選規則的漏判與誤判。請依原始 PDF 判讀，完成前不要打開 `data/holdout_key.csv`。

PDF 在 `data/pdfs_holdout_blind/`，檔名對應判讀表 `data/holdout_blind.csv` 的 `no`。

| 欄位 | 填寫值 | 判準 |
|---|---|---|
| `has_inferential` | 有／沒有／無法判斷 | 作者是否對**自己蒐集的資料**做推論統計。只有平均數、百分比算「沒有」；文獻探討引述他人的檢定結果不算 |
| `test_named` | 寫明／只說顯著／不適用 | 「寫明」指寫出檢定方法、統計量或 p 值；「只說顯著」指只寫「有（無）顯著差異」之類。`has_inferential` 不是「有」時填「不適用」 |
| `evidence_page` | PDF 頁碼 | 判為「有」或「無法判斷」時，填依據所在頁 |
| `note` | 自由填寫 | 例如檢定只出現在圖片表格中，或只用於量表信效度 |

只寫「有顯著差異」而未說明檢定者，`has_inferential` 填「有」，`test_named` 填「只說顯著」。
檢定只用於量表信效度（例如因素分析的顯著水準）者，`has_inferential` 填「有」，並在 `note` 註明。
