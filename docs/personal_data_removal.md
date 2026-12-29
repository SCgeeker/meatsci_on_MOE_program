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

## 歷史改寫

同日依 PI 決定，用 `git filter-repo` 從所有分支的歷史清除上表檔案與 `samples/holdout60/pdfs/` 的 60 份 PDF（其中也有主持人姓名），並強制推送。各分支最新版的其他內容不變，但所有 commit 編號都改變；規則 0.1.1 的凍結 commit 現在是 `8e5bddf`。repo 文件引用的編號已更新，新舊對照表由 PI 保存，不放在 repo。

GitHub 可能仍暫存舊 commit，知道舊編號的人還能開啟，要由 repo 擁有者請 GitHub 客服清除。

## 本機對齊步驟（office 與 laptop 各做一次）

**不可直接 `git pull`、merge 或 push 舊副本**：這會把含姓名的舊歷史帶回 repo。

**先暫停 office 與 laptop 之間的同步，兩台都完成後再恢復。** 對齊時 git 會刪除本機的試跑檔，同步會把刪除傳到另一台。

在 repo 資料夾開 PowerShell，逐段執行，結果與說明不同就停下，不要往下做。

```powershell
# 1. 備份到 repo 與同步路徑之外（不含 22 GB 的 PDF）
$bk = "$HOME\tpr_backup_20261229"
robocopy data $bk /E /XD pdfs_v011
(Get-Content "$bk\records.jsonl" -Encoding UTF8).Count    # office 應為 11872

# 2. 確認沒有未提交的修改與未推送的 commit（要在 fetch 之前做）
git status --short                                        # 只能有「 M data/records.jsonl」或「??」開頭的檔案
git stash list                                            # 應該沒有輸出
git log --branches --not --remotes --oneline              # 應該沒有輸出

# 3. 對齊：目前分支改成 GitHub 的新版本
git fetch --prune origin
$b = git branch --show-current
git reset --hard "origin/$b"

# 4. 只補回被刪掉的檔案，不覆蓋現有檔案
robocopy $bk data /E /XC /XN /XO

# 5. 確認
(Get-Content data\records.jsonl -Encoding UTF8).Count     # 與第 1 步相同
git status --short                                        # 不應出現上表移出的檔案

# 6. 刪除其他舊的本機分支（之後 git switch <分支> 會從 GitHub 重新建立）
git branch | Where-Object { $_ -notmatch '^\*' } | ForEach-Object { git branch -D $_.Trim() }
```

- robocopy 的結束代碼 0–7 都是成功。
- laptop 若沒有完整清單，第 1 步的筆數會是 30，其餘步驟相同。
- 第 3 步的 `reset --hard` 只在第 1、2 步都正確時才安全。
- 步驟只在 Linux 上模擬過 git 的部分，PowerShell 指令未在 Windows 實測。
- 備份至少保留到兩台都完成。
