# 量化研究報告應呈現的統計資訊：標準清單與 v0.2 編碼本缺口

> 快照：2026-12-19 匯出自（含當日第 29 項修訂） Claude Doc（2026-12-18 建立）。最新版以線上文件為準：https://claude.ai/artifact/Riz1fhghCUYWqzymNsWzD8

本文件是編碼本 v0.2 的背景文件，會持續補充；新增標準或修改對照時記在文末「更新紀錄」。

## 摘要

現行報告標準要求的統計資訊整理成 42 項，v0.2 草案有對應欄位的 18 項，部分對應 9 項，完全沒有欄位的 14 項，另 1 項不適用。

缺口最值得補的是：各組各時點的描述統計、樣本數規劃、效果量的種類與算法、基線等同與差異流失、分析計畫或預先登記是否可取得，以及資料與程式是否公開。這些項目在 APA JARS-Quant 與 CONSORT 2025 都列為必報，且直接影響讀者能否重算效果量或查核結論。

本文件只列標準與對照，不更動編碼本或凍結的規則 0.1.1。PI 已定凡在保留樣本出現過的資訊都保留；缺口項目是否出現在樣本中尚未查核，新增與否由 PI 決定。

## 參考標準

教學實踐報告多為非隨機、以既有班級施作的介入評估，因此以 JARS-Quant 為主，CONSORT 2025 與 TREND 補充介入評估的流程項目，WWC 補充教育研究特有的流失與基線要求。

| 標準 | 適用範圍 | 對本研究的用處 |
| --- | --- | --- |
| [APA JARS-Quant](https://doi.org/10.1037/amp0000191)（Appelbaum et al., 2018） | 心理與教育的量化研究；含實驗、非實驗、單一受試者模組 | 主標準：樣本、測量、分析、結果、詮釋的完整清單 |
| [CONSORT 2025](https://doi.org/10.1136/bmj-2024-081123)（Hopewell et al., 2025） | 隨機試驗；30 項，新增開放科學章節（登錄、計畫書與分析計畫、資料與程式、經費） | 樣本數規劃、參與者流程、各組結果與信賴區間、缺漏處理、事先與事後分析的區分 |
| [CONSORT-SPI 2018](https://doi.org/10.1186/s13063-018-2733-1)（Montgomery et al., 2018） | 社會與心理介入的隨機試驗 | 對照組實際接受什麼、實施忠實度、群集層次 |
| [TREND](https://doi.org/10.2105/AJPH.94.3.361)（Des Jarlais et al., 2004） | 非隨機的介入評估 | 分派方式、基線等同、未隨機時的偏誤控制 |
| [STROBE](https://doi.org/10.1371/journal.pmed.0040296)（von Elm et al., 2007） | 觀察性研究 | 相關或迴歸設計的干擾變項與限制 |
| [WWC Handbook v5.0](https://memphis.edu/crep/pdfs/resources/wwc-handbook-ver5_0-0-508_1.pdf)（What Works Clearinghouse, 2022） | 教育介入的證據評等 | 整體與差異流失、基線等同、群集分派 |
| [TOP Guidelines](https://doi.org/10.1126/science.aab2374)（Nosek et al., 2015） | 期刊透明度政策 | 資料、程式、材料公開與預先登記 |
| [BARG](https://doi.org/10.1038/s41562-021-01177-7)（Kruschke, 2021） | 貝氏分析 | 先驗、收斂、敏感度（樣本中若出現貝氏分析時用） |

統計報告原則另參考 [Wilkinson & TFSI (1999)](https://doi.org/10.1037/0003-066X.54.8.594)、[ASA p 值聲明](https://doi.org/10.1080/00031305.2016.1154108)（Wasserstein & Lazar, 2016）與 [Cumming (2014)](https://doi.org/10.1177/0956797613504966)：報效果量與區間估計，不單憑 p 值下結論。

## 各類統計資訊的要點

標準要求的資訊分成六類，每類的共同目的是讓讀者能重建分析、重算效果量並判斷結論是否站得住。完整 42 項與 v0.2 的對照見下一節。

- **設計與樣本**：寫明設計與分派方式（隨機、既有班級或自選），以及樣本數怎麼決定。教學現場常由修課人數決定樣本，標準仍要求說明理由與可偵測的效果大小（[Lakens, 2022](https://doi.org/10.1525/collabra.33267)）。介入評估要列出各組各時點的人數、流失原因、基線特徵與前測差異（CONSORT 2025 第 22、25 項；WWC v5.0 第三章）。
- **測量**：工具來源、計分方式、本樣本的信度，以及效度證據；只報信度不足以支持分數的解讀（[Flake & Fried, 2020](https://doi.org/10.1177/2515245920952393)）。有評分者時要寫一致性指標的種類，例如 ICC 要寫明模型、類型與定義（[Koo & Li, 2016](https://doi.org/10.1016/j.jcm.2016.02.012)），內容編碼建議用 Krippendorff’s α（[Hayes & Krippendorff, 2007](https://doi.org/10.1080/19312450709336664)）。
- **分析計畫**：事先界定主要結果，區分驗證性與事後分析，並說明預先登記或分析計畫在哪裡可以查到；未揭露的分析彈性會提高偽陽性（[Simmons et al., 2011](https://doi.org/10.1177/0956797611417632)；[Nosek et al., 2018](https://doi.org/10.1073/pnas.1708274114)）。另要寫檢定或模型、共變項、前提檢定、缺漏資料的數量與處理（[Sterne et al., 2009](https://doi.org/10.1136/bmj.b2393)）、多重比較、顯著水準與軟體版本。以班級分派時要處理群集，並報告組內相關（[Hedges, 2007](https://doi.org/10.3102/1076998606298043)）。
- **結果**：各組各時點的 n、平均數與標準差，統計量、自由度、確切 p 值、效果量與信賴區間。前後測設計的效果量有多種算法，數值可相差很大，因此要寫明公式（[Morris, 2008](https://doi.org/10.1177/1094428106291059)）。所有預定分析都要報告，含不顯著者，並報告敏感度分析。
- **詮釋**：依效果量與區間說明實務意義，而不只說是否顯著（[ASA, 2016](https://doi.org/10.1080/00031305.2016.1154108)）；教育介入效果量的合理參照與心理學實驗不同（[Kraft, 2020](https://doi.org/10.3102/0013189X20912798)）。因果用語要與設計相稱，並寫出限制與可推論範圍。
- **開放與倫理**：資料、程式與材料的取得方式（CONSORT 2025 第 4 項；[TOP](https://doi.org/10.1126/science.aab2374)），倫理審查與知情同意，經費與利益衝突。

## 與 v0.2 草案欄位的對照

對照對象是 PR #1 分支 `claude/project-thread-iqp3yl` 上 `codebook/manual_coding_v0.2_draft.yaml`（commit `636e7e3`）。「部分」表示有相關欄位，但未涵蓋標準要求的全部內容，缺的部分寫在欄位後。

| # | 類別 | 標準項目 | 主要出處 | v0.2 對應欄位 | 狀態 |
| --- | --- | --- | --- | --- | --- |
| 1 | 設計與樣本 | 研究設計類型 | JARS；TREND | `design_type`、`n_timepoints` | 已有 |
| 2 | 設計與樣本 | 分派方式（隨機、既有班級、自選）與分派單位 | CONSORT 17–19；TREND | `assignment_unit`；缺分派方式 | 部分 |
| 3 | 設計與樣本 | 樣本數規劃、檢定力分析或樣本數理由 | CONSORT 16a；JARS；Lakens 2022 | 無 | 缺 |
| 4 | 設計與樣本 | 參與者納入條件與招募方式 | JARS；CONSORT | `exclusion_reported`；缺招募方式 | 部分 |
| 5 | 設計與樣本 | 參與者基線特徵（年級、科系、性別等） | JARS；CONSORT 25 | 無 | 缺 |
| 6 | 設計與樣本 | 參與者流程：各組各時點的修課、施測、分析人數與流失原因 | CONSORT 22a–b、26；WWC | `enrolled_n_reported`、`analysed_n_reported`、`n_difference_explained`；未分組、未分時點 | 部分 |
| 7 | 設計與樣本 | 整體與差異流失（各組流失率） | WWC | 無 | 缺 |
| 8 | 設計與樣本 | 基線等同性（前測的組間差異） | WWC；TREND；CONSORT 25 | 分支 `baseline_adjusted` 只記是否調整，不記是否報告差異 | 部分 |
| 9 | 設計與樣本 | 對照組實際接受的教學 | CONSORT-SPI；TREND | 無 | 缺 |
| 10 | 設計與樣本 | 實施忠實度 | CONSORT-SPI；JARS | `implementation_checked` | 已有 |
| 11 | 測量 | 測量工具與來源 | JARS | `measure_reported` | 已有 |
| 12 | 測量 | 計分方式 | JARS | `scoring_reported` | 已有 |
| 13 | 測量 | 本樣本的信度係數 | JARS；Flake & Fried 2020 | `reliability_reported` | 已有 |
| 14 | 測量 | 效度證據 | JARS；Flake & Fried 2020 | 無 | 缺 |
| 15 | 測量 | 評分者一致性與所用指標（κ、ICC 形式、α） | JARS；Koo & Li 2016 | `n_raters`、`rater_agreement_reported`；未記指標種類 | 部分 |
| 16 | 分析計畫 | 主要與次要結果的事先界定 | CONSORT；JARS | `focal_indicator_defined` | 已有 |
| 17 | 分析計畫 | 預先登記或分析計畫的取得處 | CONSORT 2–3；TOP；Nosek et al. 2018 | 無；`analyses_reported_as_planned` 只比對報告內部 | 缺 |
| 18 | 分析計畫 | 驗證性與探索性（事後）分析的區分 | CONSORT 21d；JARS；Simmons et al. 2011 | 無 | 缺 |
| 19 | 分析計畫 | 檢定或模型名稱 | JARS | `test_name_reported` | 已有 |
| 20 | 分析計畫 | 共變項的選擇與調整 | JARS；WWC | 分支 `baseline_adjusted`；未記共變項是否事先指定 | 部分 |
| 21 | 分析計畫 | 群集或巢套的處理（組內相關、設計效果） | WWC；Hedges 2007 | `clustering_handled`、`n_clusters_per_arm`；未記組內相關 | 部分 |
| 22 | 分析計畫 | 前提檢定與違反時的處理 | JARS；Wilkinson 1999 | `assumptions_checked` | 已有 |
| 23 | 分析計畫 | 缺漏資料的數量與處理 | CONSORT 21c；JARS；Sterne et al. 2009 | `missing_data_handled_reported`、`prepost_matching_reported` | 已有 |
| 24 | 分析計畫 | 資料排除與離群值規則 | JARS；Simmons et al. 2011 | `exclusion_reported` | 已有 |
| 25 | 分析計畫 | 多重比較的處理 | JARS | `multiplicity_reported` | 已有 |
| 26 | 分析計畫 | 顯著水準與單雙尾 | JARS | `alpha_level_reported`、`tails_reported` | 已有 |
| 27 | 分析計畫 | 統計軟體與版本 | JARS | 無 | 缺 |
| 28 | 分析計畫 | 貝氏分析的先驗、收斂與敏感度 | BARG | 無 | 缺 |
| 29 | 結果 | 各組各時點的描述統計（n、平均數、標準差） | JARS；CONSORT 26 | 無 | 缺 |
| 30 | 結果 | 統計量與自由度 | JARS；Wilkinson 1999 | `test_statistic_reported`、`df_reported` | 已有 |
| 31 | 結果 | 確切 p 值 | JARS；ASA 2016 | `exact_p_reported` | 已有 |
| 32 | 結果 | 效果量及其種類與公式 | JARS；Cumming 2014；Morris 2008 | `effect_size_reported`；未記種類與公式 | 部分 |
| 33 | 結果 | 效果的信賴區間 | JARS；CONSORT 26；Cumming 2014 | `ci_reported` | 已有 |
| 34 | 結果 | 所有預定分析都有結果，含不顯著與不一致者 | JARS；CONSORT | `analyses_reported_as_planned`、`inconsistent_results_reported` | 已有 |
| 35 | 結果 | 敏感度或穩健性分析 | CONSORT 21d；JARS | 無 | 缺 |
| 36 | 結果 | 非預期效果或負面影響 | CONSORT 27 | 無 | 缺 |
| 37 | 詮釋 | 依效果量說明實務意義，不只說是否顯著 | ASA 2016；Kraft 2020 | `results_interpreted_in_text`；未要求說明效果大小 | 部分 |
| 38 | 詮釋 | 因果語言與設計相稱 | JARS；TREND | `causal_language` | 已有 |
| 39 | 詮釋 | 研究限制與可推論範圍 | JARS；CONSORT | 無 | 缺 |
| 40 | 開放與倫理 | 資料、程式與材料的取得方式 | CONSORT 4；TOP | 無 | 缺 |
| 41 | 開放與倫理 | 倫理審查與知情同意 | JARS | `ethics_review_or_consent` | 已有 |
| 42 | 開放與倫理 | 經費與利益衝突 | CONSORT 5a–b | 無；所有報告皆為教育部補助 | 不適用 |

## 使用限制與建議

這份清單是理想標準，不是教學實踐報告被要求的格式。報告沒寫某項，只表示讀者無法查核，不能稱為「未達標準」；教育部範本也沒有要求預先登記或公開資料。

- **補欄位前先查樣本**：依 PI 的保留原則，可先以關鍵詞查 60 份保留樣本是否出現第 3、5、7、9、14、17、18、27、29、35、39、40 項。查到的才考慮新增，並記入編碼本 changelog。這只用來決定欄位，不能當成編碼結果。
- **優先考慮第 29 項（描述統計）**：PI 決定（2026-12-19）只標記報告列出了哪些描述統計資訊（各組 n、平均數、標準差等），不用來重算效果量。用途是作為素材，了解使用統計方法的主持人對自己計畫的統計模型掌握到什麼程度。
- **第 32 項可加一個事實欄位**記效果量種類（例如 d、d\_z、η²、r），因為前後測設計的 d 有多種算法，數值不可直接比較（Morris, 2008）。
- **第 7、8、9 項只適用兩組分支**（two\_group\_concurrent、historical\_cohort），可放進分支欄位，不必放在共通核心。
- **第 28、36、42 項優先度低**：貝氏分析與負面影響在教學實踐報告預期罕見，經費來源全部相同。
- **本研究自己的報告**（OSF 登錄與論文）也應依 JARS-Quant 與 TOP 檢查，可與 precheck\_adaptation.md 第 6 節的缺口清單合併。

## 參考文獻

以下 DOI 均已於 2026-12-18 以 Scite 核對存在且無撤稿或更正聲明；WWC 手冊與 CONSORT 2025 的條目內容另開啟原文確認。

- Appelbaum, M., Cooper, H., Kline, R. B., Mayo-Wilson, E., Nezu, A. M., & Rao, S. M. (2018). Journal article reporting standards for quantitative research in psychology: The APA Publications and Communications Board task force report. *American Psychologist, 73*(1), 3–25. https://doi.org/10.1037/amp0000191
- Cumming, G. (2014). The new statistics: Why and how. *Psychological Science, 25*(1), 7–29. https://doi.org/10.1177/0956797613504966
- Des Jarlais, D. C., Lyles, C., Crepaz, N., & the TREND Group. (2004). Improving the reporting quality of nonrandomized evaluations of behavioral and public health interventions: The TREND statement. *American Journal of Public Health, 94*(3), 361–366. https://doi.org/10.2105/AJPH.94.3.361
- Flake, J. K., & Fried, E. I. (2020). Measurement schmeasurement: Questionable measurement practices and how to avoid them. *Advances in Methods and Practices in Psychological Science, 3*(4), 456–465. https://doi.org/10.1177/2515245920952393
- Hayes, A. F., & Krippendorff, K. (2007). Answering the call for a standard reliability measure for coding data. *Communication Methods and Measures, 1*(1), 77–89. https://doi.org/10.1080/19312450709336664
- Hedges, L. V. (2007). Effect sizes in cluster-randomized designs. *Journal of Educational and Behavioral Statistics, 32*(4), 341–370. https://doi.org/10.3102/1076998606298043
- Hopewell, S., Chan, A.-W., Collins, G. S., et al. (2025). CONSORT 2025 statement: Updated guideline for reporting randomised trials. *BMJ, 389*, e081123. https://doi.org/10.1136/bmj-2024-081123
- Koo, T. K., & Li, M. Y. (2016). A guideline of selecting and reporting intraclass correlation coefficients for reliability research. *Journal of Chiropractic Medicine, 15*(2), 155–163. https://doi.org/10.1016/j.jcm.2016.02.012
- Kraft, M. A. (2020). Interpreting effect sizes of education interventions. *Educational Researcher, 49*(4), 241–253. https://doi.org/10.3102/0013189X20912798
- Kruschke, J. K. (2021). Bayesian analysis reporting guidelines. *Nature Human Behaviour, 5*, 1282–1291. https://doi.org/10.1038/s41562-021-01177-7
- Lakens, D. (2022). Sample size justification. *Collabra: Psychology, 8*(1), 33267. https://doi.org/10.1525/collabra.33267
- Montgomery, P., Grant, S., Mayo-Wilson, E., et al. (2018). Reporting randomised trials of social and psychological interventions: The CONSORT-SPI 2018 extension. *Trials, 19*, 407. https://doi.org/10.1186/s13063-018-2733-1
- Morris, S. B. (2008). Estimating effect sizes from pretest-posttest-control group designs. *Organizational Research Methods, 11*(2), 364–386. https://doi.org/10.1177/1094428106291059
- Nosek, B. A., Alter, G., Banks, G. C., et al. (2015). Promoting an open research culture. *Science, 348*(6242), 1422–1425. https://doi.org/10.1126/science.aab2374
- Nosek, B. A., Ebersole, C. R., DeHaven, A. C., & Mellor, D. T. (2018). The preregistration revolution. *PNAS, 115*(11), 2600–2606. https://doi.org/10.1073/pnas.1708274114
- Simmons, J. P., Nelson, L. D., & Simonsohn, U. (2011). False-positive psychology. *Psychological Science, 22*(11), 1359–1366. https://doi.org/10.1177/0956797611417632
- Sterne, J. A. C., White, I. R., Carlin, J. B., et al. (2009). Multiple imputation for missing data in epidemiological and clinical research: Potential and pitfalls. *BMJ, 338*, b2393. https://doi.org/10.1136/bmj.b2393
- von Elm, E., Altman, D. G., Egger, M., et al. (2007). The Strengthening the Reporting of Observational Studies in Epidemiology (STROBE) statement. *PLoS Medicine, 4*(10), e296. https://doi.org/10.1371/journal.pmed.0040296
- Wasserstein, R. L., & Lazar, N. A. (2016). The ASA statement on p-values: Context, process, and purpose. *The American Statistician, 70*(2), 129–133. https://doi.org/10.1080/00031305.2016.1154108
- What Works Clearinghouse. (2022). *Procedures and standards handbook, version 5.0* (WWC 2022008REV). Institute of Education Sciences. [PDF](https://memphis.edu/crep/pdfs/resources/wwc-handbook-ver5_0-0-508_1.pdf)
- Wilkinson, L., & the Task Force on Statistical Inference. (1999). Statistical methods in psychology journals: Guidelines and explanations. *American Psychologist, 54*(8), 594–604. https://doi.org/10.1037/0003-066X.54.8.594

## 更新紀錄

| 日期 | 內容 |
| --- | --- |
| 2026-12-19 | 第 29 項依 PI 決定改寫：描述統計只標記報告列出哪些資訊，不用來重算效果量 |
| 2026-12-18 | PI 將本文件定為背景文件，持續補充 |
| 2026-12-18 | 初版：42 項標準與 v0.2 草案對照 |
