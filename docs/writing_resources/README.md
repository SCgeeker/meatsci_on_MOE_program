# 寫作資源：各階段報告彙整

本資料夾彙整專案各討論串產出的報告，供撰寫計畫書、成果報告與論文時引用，也作為各文件的測試版本（快照）。

- 已在 `docs/` 的文件**只列連結不複製**，以原檔為準。
- 原本是線上 Claude Doc 的文件放快照；線上版仍持續更新，**引用前先比對線上版**，有更新時重新匯出覆蓋快照並註明日期。
- 依專案規範，所有內容只呈現整體或分組結果，不點名個別計畫或主持人。

## 讀這些文件前：研究設計已在 2026-12-29、30 改定

各快照寫於改定之前，內文的 RQ1–RQ4 與 v0.2 欄位都是舊設計。引用時依下表對應：

| 快照中的說法 | 現行設計 |
|---|---|
| RQ1（設計與模型的符合度）、RQ2（報告透明度）、RQ3（後續發表） | 不在本研究範圍；相關整理只作背景 |
| RQ4（趨勢與學門差異） | 唯一的研究問題：推論統計使用的痕跡如何隨年度與學門改變 |
| v0.2 的描述統計、透明度與設計分支欄位 | 不編；只編主要指標（焦點檢定是否對應研究問題），另描述效果大小與不顯著結果的解讀 |
| 兩位人工編碼員，AI 為第三位 | 三到四個 AI 模型各自編碼，PI 盲編 150 份並檢核其餘 450 份 |

線上快照重新匯出時，內文可能仍是舊說法，以本表為準。

## 索引

| 主題 | 文件 | 狀態 | 寫作用途 |
|---|---|---|---|
| 研究計畫 | [`../research_plan.md`](../research_plan.md) | 草案；多數章節為舊設計 | 早期設計的紀錄，不可直接當作計畫書主體 |
| 保留樣本判讀說明 | [`../holdout_coding.md`](../holdout_coding.md) | 定稿 | 方法：人工判讀判準 |
| 保留樣本結果 | [`../holdout_results.md`](../holdout_results.md) | 定稿 | 方法／結果：篩選規則 0.1.1 的漏判與誤判 |
| 保留樣本建議 | [`../holdout_recommendations.md`](../holdout_recommendations.md) | 供 PI 決定 | 抽樣框架、量測誤差、限制 |
| PreCheck 評判原則 | [`../precheck_adaptation.md`](../precheck_adaptation.md) | PI 已定方向 | 編碼與分析設計 |
| 成果報告格式（114 年度原檔、111–113 年度推測） | [`../report_template_notes.md`](../report_template_notes.md) | 114 年度為原檔；111–113 年度為推測 | 研究背景、範本版本判斷、各年度篇幅規定 |
| 學門格式與內容差異 | `../discipline_profile.md`（[PR #1](https://github.com/SCgeeker/meatsci_on_MOE_program/pull/1)，合併後生效） | 待合併 | 編碼系統選擇的紀錄（PI 曾選 C；設計分支現已不編） |
| v0.2 編碼本草案 | `../../codebook/manual_coding_v0.2_draft.yaml`（PR #1） | 草案，未試編 | 編碼欄位；只編 `coding_scope` 列出的部分 |
| 量化報告統計資訊清單（42 項） | [`reporting_standards_checklist.md`](reporting_standards_checklist.md)（[線上版](https://claude.ai/artifact/Riz1fhghCUYWqzymNsWzD8)） | **持續更新的背景文件** | 報告標準（JARS-Quant、CONSORT 2025 等）與 v0.2 缺口；文獻回顧、編碼依據 |
| 教學實踐計畫與期刊的統計規範 | [`funder_journal_stat_guidelines.md`](funder_journal_stat_guidelines.md)（[線上版](https://claude.ai/artifact/9BEUGhSFfsFgSWHSL6DWQ9)） | 快照；已補 114 年度格式；111、112 及 113 年度一年期原檔無法取得 | 研究背景：制度未要求，缺漏記為「未報告」 |
| 良好統計實務 | [`good_statistical_practice.md`](good_statistical_practice.md) | 初版，待 PI 審閱 | 主張、設計和模型是否相稱；問卷資料、小樣本、非隨機分派、教師即研究者的建議做法（建議，不是評分標準） |
| 後設科學領域定位 | [`metascience_landscape.md`](metascience_landscape.md)、[`metascience_conference_coding.csv`](metascience_conference_coding.csv) | 快照；單人分類 | 研究缺口與貢獻、投稿定位 |

## 更新方式

1. 線上文件更新後，從 Claude Doc 匯出 Markdown，覆蓋對應快照，並更新檔頭的快照日期。
2. 新的討論串報告：若已進 `docs/`，在上表加連結；若只在線上或專案檔案，放快照到本資料夾再加列。
3. 不在此放程式標籤、個別判讀結果或 `data/holdout_*` 內容。
