# 什麼是適合教學實踐研究的良好統計實務？

2026-12-19 初版。這份文件提供建議，**不是評分標準**。教育部格式沒有要求的內容，不能拿來當成報告的缺失（見 [`funder_journal_stat_guidelines.md`](funder_journal_stat_guidelines.md)）。

每條建議都標出依據的類型：

- **【規範】**：教育部文件或說明會資料的明文。
- **【文獻】**：經 Scite 查證、確認存在且沒有撤稿紀錄的文獻。
- **【判斷】**：本專案的判斷，還沒有文獻或規範支持，可以討論。

## 0. 緣起與定位

PI 觀察到，使用問卷的報告常常逐題列出描述統計。這可能是參考範本，或照別人的建議做，作者也不確定哪種做法最適合自己的報告。**這是 PI 的觀察，還沒有經過系統編碼，不是研究結果。**

本文件和另外兩份寫作資源的分工如下：

| 文件 | 回答的問題 |
|---|---|
| [`reporting_standards_checklist.md`](reporting_standards_checklist.md) | 國際報告標準要求報告哪些統計資訊（42 項） |
| [`funder_journal_stat_guidelines.md`](funder_journal_stat_guidelines.md) | 教育部和期刊實際規定了什麼 |
| 本文件 | 在教學現場的條件下，哪些統計做法適合，理由是什麼 |

## 1. 「好」要先問：這份報告想提出哪一種主張？

統計做法本身沒有好壞。它是不是好的做法，要看它能不能支持報告想提出的主張。本專案早期的 RQ1（設計和模型是否相符）也是從這個立場出發；2026-12-29 改定設計後，RQ1 不再是研究問題。

**教學實踐研究的知識目的。** 教育部對教學實踐研究的定義是：教師從教育現場提出問題，「採取適當之研究方法及評量工具檢證成效之歷程」【規範：作業要點第二點，見 `funder_journal_stat_guidelines.md`】。說明會也把它描述成由教學現場驅動、系統性反省之後回饋現場的歷程【規範：[臺師大說明簡報](https://tpr.ntue.edu.tw/var/file/53/1053/img/1210/307329502.pdf)第 6 頁】。SoTL 文獻同樣把公開與同儕檢視，看作「教學的學術」和「有學養的教學」之間的分界（Hutchings & Shulman, 1999）【文獻】。Felten (2013) 提出的 SoTL 良好實務原則包括：探究學生學習、立足於脈絡、方法健全、與學生合作，以及適當公開【文獻】。

這些來源把教學實踐研究放在「改進自己的教學，並讓同儕可以檢視」的位置。它們沒有要求研究結果能推論到所有大學生。由此可以分出三種主張，每一種需要的統計支持都不一樣【判斷】：

| 主張 | 例句 | 需要的統計支持 | 不能支持的延伸 |
|---|---|---|---|
| **描述**：這班學生在這門課發生了什麼 | 「期末有 80% 學生能完成專題」 | 描述統計、分布、完整的 n | 「因為教法而進步」 |
| **檢證**：這次的教學調整和成效的改變有關 | 「前後測平均提升 0.5 個標準差」 | 合適的比較基準、效果量和區間、對設計限制的說明 | 「這套教法在其他學校也有效」 |
| **推論**：這套教學法在其他班級、學期或學校也有效 | 「建議各校採用」 | 多班或多學期資料、把班級當成抽樣單位的模型 | 只有一班資料時，這類主張無法成立 |

**主張和模型對不上，是常見的問題來源。** Yarkoni (2022) 指出，研究者用文字提出的主張，常常比統計模型實際能支持的範圍更廣。例如模型只把學生當成隨機變異的來源，結論卻推廣到其他班級和教材【文獻】。教學實踐報告最常見的版本是：只有一班的單組前後測，卻在結論寫「本教學法能提升學習成效」【判斷】。所以本文件的判準是**主張的範圍有沒有超出設計和模型能支持的範圍**，而不是用了多少統計方法。

**不要把「顯著」當成結論。** 統計學界已有大量討論，反對把 p < .05 當成有效、無效的二分判準（Wilkinson & TFSI, 1999; Amrhein et al., 2019）【文獻】。小班樣本的 p 值很不穩定，報告改變的大小和不確定性，比宣告「達顯著」更有資訊量【判斷】。

## 2. 問卷資料

### 2.1 單題和量表是兩回事

- **單一 Likert 題目**是次序資料，選項之間的距離不一定相等。只有一題時，報告各選項的次數分布或中位數，比平均數更貼近資料（Jamieson, 2004; Sullivan & Artino, 2013）【文獻】。Clason & Dormody (1994) 專門討論了單一 Likert 型題目的分析方法【文獻】。
- **多題加總或平均成的量表分數**比較接近連續變項，用平均數和 t 檢定通常可以接受。參數檢定對 Likert 資料相當穩健（Norman, 2010）【文獻】。Boone & Boone (2012) 也區分「Likert 型題目」和「Likert 量表」，建議兩者用不同的統計【文獻】。
- 爭議點在於：即使是量表分數，把次序資料當成等距資料分析，仍可能得到錯誤的組間差異，甚至方向相反（Liddell & Kruschke, 2018）【文獻】。替代做法是次序迴歸（Bürkner & Vuorre, 2019）【文獻】。小規模的教學實踐報告不一定需要用到它，但這是知道的人可以選擇的做法【判斷】。

### 2.2 什麼時候逐題報告，什麼時候報總分或構面分數

【判斷】，依研究問題決定：

| 情況 | 建議 |
|---|---|
| 題目本身就是研究問題，例如問學生對課程各環節的回饋 | 逐題報告**次數分布**，不必逐題檢定 |
| 用現成或自編的多題量表測一個構念，例如學習動機 | 報告構面分數（M、SD、n）和信度，正文不逐題列出 |
| 自編題目沒有做過信效度分析 | 逐題描述，不要加總成「量表分數」，在限制中說明 |
| 想找出哪一題特別低，作為教學診斷 | 逐題描述可以放附錄，正文只寫結論 |

量表分數要說明題目怎麼歸入構面，並附上信度。測量的依據沒有交代清楚時，讀者無法判斷分數代表什麼（Flake & Fried, 2020）【文獻】。信度係數建議用 ω，或至少說明 α 的前提假設（Dunn et al., 2014）【文獻】。

### 2.3 逐題檢定與多重比較

逐題做前後測檢定時，若每題的檢定都用 α = .05，檢定 20 題就算教學毫無效果，平均也會有 1 題「達顯著」【文獻：多重比較的基本機率，見 Benjamini & Hochberg, 1995】。

文獻對要不要校正沒有共識：

- **主張校正**：控制偽陽性比例，例如 FDR（Benjamini & Hochberg, 1995）【文獻】。
- **主張不必機械式校正**：Rothman (1990) 認為校正會把真正的效果一起壓掉。Gelman et al. (2012) 主張用多層次模型同時估計各題，讓估計值向整體平均收縮，以此處理多重比較的問題【文獻】。

本專案的建議是事先指定主要結果，例如量表總分或一兩個構面，只對它們做檢定。逐題結果當成描述性的探索資料，並在文中寫明哪些是事先指定的，哪些是事後看的【判斷】。這也是 42 項清單第 32 項（事後分析的區分）的精神。

### 2.4 逐題表格放哪裡

正文只放回答研究問題所需的摘要表，逐題表格放附錄【判斷】。114 年度格式的篇幅上限包含附件（一年期 3–25 頁，見 `funder_journal_stat_guidelines.md`），所以附錄也要精簡。

## 3. 描述統計要配合模型

報告哪些描述統計，要依研究問題和使用的分析來決定，不是列得越多越好（Wilkinson & TFSI, 1999）【文獻＋判斷】。判斷的問題是：**讀者需要哪些數字，才能理解並檢查你的推論？**

例如單組前後測做配對 t 檢定時，讀者需要的是配對樣本數、前後測的平均數和標準差，以及差異分數的標準差或前後測相關。這是因為配對設計的效果量算法不只一種，數值也可能差很多（Morris, 2008; Dimitrov & Rumrill, 2003）【文獻】。各設計最少要報哪些描述統計，見 PR #1 的 v0.2 編碼本草案（`codebook/manual_coding_v0.2_draft.yaml`，**草案，尚未試編**），本文件不重複列出。

本專案原本打算標記報告列出了哪些描述統計（PI 決定，2026-12-19）。2026-12-30 PI 改定編碼欄位，描述統計不再編碼，因此本節只是實務建議，沒有對應的研究結果。

## 4. 教學現場的常見條件

| 條件 | 建議做法 | 可以下的結論 |
|---|---|---|
| **單班或少數班級** | 寫明分析單位。學生在同一班內彼此相關，以學生為單位的檢定會低估標準誤（Hedges, 2007; Hedges & Hedberg, 2007）【文獻】。只有一兩班時，模型無法估計班級層次的變異【判斷】 | 結論限定在「這個班」，不推論到其他班級（見第 1 節的表） |
| **樣本小** | 說明樣本數怎麼決定。用整班修課人數，本身就是正當的理由，因為資源限制和「測量整個母體」都是 Lakens (2022) 列出的樣本數依據【文獻】。報告效果量和信賴區間 | 區間很寬時，要明說「無法排除效果很小或沒有效果」 |
| **沒有隨機分派**（兩班比較、與往屆比較） | 報告前測或背景是否相當，以前測當共變項（Vickers & Altman, 2001）【文獻】。說明兩組在教師、時段、評量上的差異 | 「實驗班表現較好」，不寫成「教法造成差異」 |
| **兩組各自檢定** | 不要用「實驗組顯著、對照組不顯著」推論兩組有差別，要直接檢定組別差異或交互作用（Gelman & Stern, 2006）【文獻】 | 以交互作用或組間差異的估計為準 |
| **前後測配對不全** | 報告配對數和流失人數。不要把只填一次的學生混進配對檢定。可以比較流失者和留下者的前測，作為敏感度分析【判斷】 | 結論只適用於完成兩次測量的學生 |
| **單組前後測** | 可以描述改變的大小。成熟、練習效應、測驗熟悉度都可能造成進步（Dimitrov & Rumrill, 2003）【文獻】 | 「學生在學期中進步了」，不寫成「因為教法而進步」 |
| **效果量的參照** | 研究者自編測驗、短期、近端的測量，效果量通常比標準化測驗大（Kraft, 2020）【文獻】 | 和文獻比較效果量時，要說明測量的性質 |
| **教師同時是研究者** | 見下段 | 見下段 |

### 教師同時是研究者

教學實踐研究依定義就是教師研究自己的教學【規範：作業要點第二點】。所以「教師就是研究者」不是要避免的缺點，而是這類研究的出發點。教師研究的文獻也是把它當成一種正當的知識形式來討論（Cochran-Smith & Lytle, 1999）【文獻】。

**和 Teaching of Psychology 的對照。** 心理學的 SoTL 社群也是由授課教師研究自己的課：教師改變課程設計和教法，再評估改變的結果，並以「科學家—教育者」模式為目標。Teaching of Psychology 是這類研究較早的發表管道之一（Gurung & Landrum, 2014）【文獻】。但這份期刊不是每篇都屬於這一類，它也收教學示範、教學技巧和對授課教師的全國調查，例如 Panjwani et al. (2017) 調查的對象是 126 位授課教師，不是作者自己的學生【文獻】。

兩者的差別在於研究者的訓練和研究規範【判斷】：

| | Teaching of Psychology 的實證文章 | 教學實踐研究計畫 |
|---|---|---|
| 研究者 | 多為心理學者，用本行受過訓練的方法研究自己的教學 | 跨各學門的教師，不一定受過所用方法的訓練 |
| 研究規範 | 期刊明文要求檢定力分析、所有檢定的效果量、開放科學聲明、倫理核准編號（見 `funder_journal_stat_guidelines.md`） | 教育部格式只要求描述研究方法與工具，研究倫理以外沒有方法上的明文規範 |
| 研究取向 | 以量化實證為主【判斷，未計數】 | PI 目視觀察有相當比例採質性研究【觀察，未經系統編碼】 |

所以 Teaching of Psychology 可以看成「受過研究訓練的教師，在明確的研究規範下研究自己的教學」的典型。教學實踐研究則是「各學門教師，在沒有明確研究規範的情況下研究自己的教學」。這裡用「研究規範」而不是「統計規範」，是因為不少計畫採用質性研究，好的實務也包括質性研究的嚴謹性，不只是統計。同一個社群也有人主張 SoTL 研究要有方法上的基準：研究可以排成從軼事到嚴謹設計的連續光譜，並以心理科學的設計與分析標準作為努力目標（Wilson-Doenges & Gurung, 2013）【文獻】。

會帶來的問題有兩類：

- **學生的處境**：教育部說明會的研究倫理簡報要求在告知同意時讓學生了解，不參與研究或中途退出，「均不影響其權益（成績、考試、其他評量分數與權益等）」。研究設計應「對研究對象（學生）干預最小、影響最少」，取得同意「不得以強制、利誘或其他不正當方式為之」【規範：[109 年說明會研究倫理簡報](https://cfd.kmu.edu.tw/images/教學實踐研究計畫/03撰寫研究計畫應留意的研究倫理與學術倫理.pdf)第 15 頁與補充內容】。
- **資料的品質**【判斷】：評分者和成效的受益者是同一人時，評分可能不自覺地偏向預期的結果。學生在授課教師面前填問卷，也可能傾向給好評。可行的做法包括匿名填答、成績送出後才填問卷、由他人或盲評評分，以及在限制中說明這些安排。目前還沒有找到直接討論教學實踐研究這兩種偏誤的文獻，所以這段列為判斷。

## 5. 逐題描述統計的建議從哪裡來

**未查得。** 2026-12-19 檢查過的教育部相關文件，都沒有建議逐題報告描述統計：

- 109、110、114 年度成果報告格式（見 `funder_journal_stat_guidelines.md` 與 `../report_template_notes.md`）
- [109 年說明會研究倫理簡報](https://cfd.kmu.edu.tw/images/教學實踐研究計畫/03撰寫研究計畫應留意的研究倫理與學術倫理.pdf)
- [臺師大說明簡報](https://tpr.ntue.edu.tw/var/file/53/1053/img/1210/307329502.pdf)：方法部分只寫「採用適當的研究方法與評量工具，檢證實踐研究成效」
- [中山大學撰寫說明](https://oaa.nsysu.edu.tw/static/file/3/1003/attach/31/pta_176571_9487693_34293.pdf)：要求「提出可具體觀察與比較的學習成效指標」，沒有規定呈現方式

網路搜尋找到的多半是個別計畫的成果報告。依專案規範不點名個別計畫，也不能把個別報告的寫法當成這種做法的來源。

**待查**：

- 各校教學發展中心的撰寫工作坊教材
- 國內常用統計教科書的問卷分析章節
- 統計軟體預設報表的呈現方式，例如 SPSS 的描述統計輸出

查到之前，不推測這種做法的來源。

## 參考文獻

- Amrhein, V., Greenland, S., & McShane, B. (2019). Scientists rise up against statistical significance. *Nature, 567*, 305–307. https://doi.org/10.1038/d41586-019-00857-9
- Benjamini, Y., & Hochberg, Y. (1995). Controlling the false discovery rate: A practical and powerful approach to multiple testing. *Journal of the Royal Statistical Society: Series B, 57*(1), 289–300. https://doi.org/10.1111/j.2517-6161.1995.tb02031.x
- Boone, H. N., & Boone, D. A. (2012). Analyzing Likert data. *Journal of Extension, 50*(2). https://doi.org/10.34068/joe.50.02.48
- Bürkner, P.-C., & Vuorre, M. (2019). Ordinal regression models in psychology: A tutorial. *Advances in Methods and Practices in Psychological Science, 2*(1), 77–101. https://doi.org/10.1177/2515245918823199
- Clason, D. L., & Dormody, T. J. (1994). Analyzing data measured by individual Likert-type items. *Journal of Agricultural Education, 35*(4), 31–35. https://doi.org/10.5032/jae.1994.04031
- Cochran-Smith, M., & Lytle, S. L. (1999). The teacher research movement: A decade later. *Educational Researcher, 28*(7), 15–25. https://doi.org/10.2307/1176137
- Dimitrov, D. M., & Rumrill, P. D. (2003). Pretest-posttest designs and measurement of change. *Work, 20*(2), 159–165. https://doi.org/10.3233/wor-2003-00285
- Dunn, T. J., Baguley, T., & Brunsden, V. (2014). From alpha to omega: A practical solution to the pervasive problem of internal consistency estimation. *British Journal of Psychology, 105*(3), 399–412. https://doi.org/10.1111/bjop.12046
- Felten, P. (2013). Principles of good practice in SoTL. *Teaching & Learning Inquiry, 1*(1), 121–125. https://doi.org/10.2979/teachlearninqu.1.1.121
- Flake, J. K., & Fried, E. I. (2020). Measurement schmeasurement: Questionable measurement practices and how to avoid them. *Advances in Methods and Practices in Psychological Science, 3*(4), 456–465. https://doi.org/10.1177/2515245920952393
- Gelman, A., Hill, J., & Yajima, M. (2012). Why we (usually) don't have to worry about multiple comparisons. *Journal of Research on Educational Effectiveness, 5*(2), 189–211. https://doi.org/10.1080/19345747.2011.618213
- Gelman, A., & Stern, H. (2006). The difference between "significant" and "not significant" is not itself statistically significant. *The American Statistician, 60*(4), 328–331. https://doi.org/10.1198/000313006X152649
- Gurung, R. A. R., & Landrum, R. E. (2014). Editorial. *Scholarship of Teaching and Learning in Psychology, 1*(S), 1–2. https://doi.org/10.1037/h0099859
- Hedges, L. V. (2007). Effect sizes in cluster-randomized designs. *Journal of Educational and Behavioral Statistics, 32*(4), 341–370. https://doi.org/10.3102/1076998606298043
- Hedges, L. V., & Hedberg, E. C. (2007). Intraclass correlation values for planning group-randomized trials in education. *Educational Evaluation and Policy Analysis, 29*(1), 60–87. https://doi.org/10.3102/0162373707299706
- Hutchings, P., & Shulman, L. S. (1999). The scholarship of teaching: New elaborations, new developments. *Change, 31*(5), 10–15. https://doi.org/10.1080/00091389909604218
- Jamieson, S. (2004). Likert scales: How to (ab)use them. *Medical Education, 38*(12), 1217–1218. https://doi.org/10.1111/j.1365-2929.2004.02012.x
- Kraft, M. A. (2020). Interpreting effect sizes of education interventions. *Educational Researcher, 49*(4), 241–253. https://doi.org/10.3102/0013189X20912798
- Lakens, D. (2022). Sample size justification. *Collabra: Psychology, 8*(1), 33267. https://doi.org/10.1525/collabra.33267
- Liddell, T. M., & Kruschke, J. K. (2018). Analyzing ordinal data with metric models: What could possibly go wrong? *Journal of Experimental Social Psychology, 79*, 328–348. https://doi.org/10.1016/j.jesp.2018.08.009
- Morris, S. B. (2008). Estimating effect sizes from pretest-posttest-control group designs. *Organizational Research Methods, 11*(2), 364–386. https://doi.org/10.1177/1094428106291059
- Norman, G. (2010). Likert scales, levels of measurement and the "laws" of statistics. *Advances in Health Sciences Education, 15*(5), 625–632. https://doi.org/10.1007/s10459-010-9222-y
- Panjwani, A. A., Gurung, R. A. R., & Revenson, T. A. (2017). The teaching of undergraduate health psychology. *Teaching of Psychology, 44*(3), 268–273. https://doi.org/10.1177/0098628317712786
- Rothman, K. J. (1990). No adjustments are needed for multiple comparisons. *Epidemiology, 1*(1), 43–46. https://doi.org/10.1097/00001648-199001000-00010
- Sullivan, G. M., & Artino, A. R. (2013). Analyzing and interpreting data from Likert-type scales. *Journal of Graduate Medical Education, 5*(4), 541–542. https://doi.org/10.4300/JGME-5-4-18
- Vickers, A. J., & Altman, D. G. (2001). Analysing controlled trials with baseline and follow up measurements. *BMJ, 323*(7321), 1123–1124. https://doi.org/10.1136/bmj.323.7321.1123
- Wilkinson, L., & the Task Force on Statistical Inference. (1999). Statistical methods in psychology journals: Guidelines and explanations. *American Psychologist, 54*(8), 594–604. https://doi.org/10.1037/0003-066X.54.8.594
- Wilson-Doenges, G., & Gurung, R. A. R. (2013). Benchmarks for scholarly investigations of teaching and learning. *Australian Journal of Psychology, 65*(1), 63–70. https://doi.org/10.1111/ajpy.12011
- Yarkoni, T. (2022). The generalizability crisis. *Behavioral and Brain Sciences, 45*, e1. https://doi.org/10.1017/S0140525X20001685

所有文獻都在 2026-12-19 經 Scite 查證：DOI 存在，沒有撤稿紀錄。Carifio & Perla (2007) 內容相關，但它的期刊列在 Scite 的掠奪性期刊名單上，所以不引用。

## 更新紀錄

| 日期 | 內容 |
|---|---|
| 2026-12-31 | 依 PI 2026-12-29、30 的決定，更正 RQ1 與描述統計編碼的說法 |
| 2026-12-19 | 第 4 節新增與 Teaching of Psychology 的對照；依 PI 意見用「研究規範」而非「統計規範」，因為不少計畫採質性研究 |
| 2026-12-19 | 初版。PI 確認大綱：「教師同時是研究者」以教育部文件為依據；描述統計對照表只連到 PR #1；本文件偏重科學哲學層次的定位（第 1 節） |
