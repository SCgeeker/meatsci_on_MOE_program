# 移除主持人個資：範圍與本機更新步驟

2026-12-29 依 PI 要求處理。本檔不列任何姓名。

## 範圍

| 檔案 | 內容 | 處理 |
|---|---|---|
| `data/records.jsonl` | 試抓清單 30 筆 | 移出版本控制 |
| `data/screen.jsonl`、`data/abstracts.jsonl`、`data/method_screen.csv` | 17 份試跑紀錄，含姓名、方法段落與程式標籤 | 移出版本控制 |
| `data/text_samples/`（5 份） | 報告全文 | 移出版本控制 |
| `data/discover/page1_records.json`、`page2.html` | 清單擷取 | 移出版本控制 |
| `data/probe/page1.html`、`page1.png`、`rows_sample.json` | 清單擷取與截圖 | 移出版本控制 |
| `data/discover/discover_report.json`、`network_log.json` | 網站機制的證據，各夾帶少數清單紀錄（部分為亂碼編碼的姓名） | 保留檔案，姓名、職稱、系所、學校、計畫名稱改為 `[已移除]` |

程式與測試不需要 repo 內有這些檔案。但 `holdout_sample.py` 與 `pilot_sample.py` 要讀**本機**的 `data/abstracts.jsonl`、`data/screen.jsonl` 來排除看過的報告，所以本機的檔案要留著。

移出後，舊 commit 仍看得到這些內容，要改寫歷史才能清除。

## 本機更新步驟（office 與 laptop 各做一次）

更新時，git 會刪除本機未改過的上述檔案；`data/records.jsonl` 若已改成完整版，git 會停下來拒絕更新。**此時不要用 `git stash`、`git checkout -f` 或 `git reset --hard` 繞過**，照下列步驟做。

**先暫停 office 與 laptop 之間的同步，兩台都完成後再恢復。** 同步會把一台的刪除傳到另一台。

在 repo 資料夾開 PowerShell，逐段執行，前一段結果不對就停下。

```powershell
# 1. 備份到 repo 與同步路徑之外（不含 22 GB 的 PDF）
$bk = "$HOME\tpr_backup_20261229"
robocopy data $bk /E /XD pdfs_v011
(Get-Content "$bk\records.jsonl" -Encoding UTF8).Count    # office 應為 11872

# 2. 確認沒有其他未提交的修改；除了 data/records.jsonl，有別的「 M」就先停下
git status --short

# 3. 把 records.jsonl 暫時還原成 git 的版本（完整版已在備份），再更新
git restore data/records.jsonl
git pull --ff-only

# 4. 只補回被刪掉的檔案，不覆蓋現有檔案
robocopy $bk data /E /XC /XN /XO

# 5. 確認
(Get-Content data\records.jsonl -Encoding UTF8).Count     # 與第 1 步相同
git status --short                                        # 不應出現上表移出的檔案
```

- robocopy 的結束代碼 0–7 都是成功。
- laptop 若沒有完整清單，第 1 步的筆數會是 30，其餘步驟相同。
- 本機若還有其他分支，切換到尚未更新的分支前先看 `git ls-tree -r <分支> data`；仍列出 `data/records.jsonl` 就先更新該分支。
- 確認無誤後，備份至少保留到兩台都更新完成。
