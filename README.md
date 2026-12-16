# meatsci_on_MOE_program

教育部「教學實踐研究計畫」成果報告的後設科學評估。核心問題是：量化成果所選的統計模型，與其研究設計是否相符？另外也評估報告透明度與後續發表情形。

完整研究問題、編碼流程與 multiverse / Bayesian 分析計畫見 [`docs/research_plan.md`](docs/research_plan.md)。

## 結構

| 路徑 | 用途 |
|---|---|
| `scraper/tpr_crawl.py` | 爬取 tpr.moe.edu.tw 成果清單與 PDF（probe → list → pdfs） |
| `analysis/prescreen_reports.py` | PDF 抽文字、標記設計/模型/報告線索與候選不符旗標 |
| `codebook/design_model_fit.yaml` | 關鍵字、不符規則 R1–R7、人工編碼欄位 |
| `linkage/pub_lookup.py` | 自陳發表擷取、OpenAlex 候選文獻查詢 |
| `data/` | 本機資料（不進 git） |

## 在自己的電腦執行（需台灣網路）

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium

# 1) 探勘網站結構 → 看 data/probe/summary.json 與終端機印出的建議策略
python scraper/tpr_crawl.py probe --out data/probe

# 2) 先試抓 3 頁
python scraper/tpr_crawl.py list --out data/listing.jsonl --max-pages 3
#    若 probe 顯示分頁會改網址：加 --page-param page（可 --resume 續傳）
#    若 PDF 欄是按鈕不是連結：加 --download

# 3) 下載 PDF
python scraper/tpr_crawl.py pdfs --listing data/listing.jsonl --out data/pdfs

# 4) 預篩
python analysis/prescreen_reports.py data/pdfs --out data/prescreen.csv

# 5) 自陳發表
python linkage/pub_lookup.py selfreport data/pdfs --out data/selfreported_pubs.csv
```

**請先把 `data/probe/` 的結果（summary.json、requests.json、xhr/、page1.png）提交或傳上來**，用來確認實際網站的結構，必要時調整 selector 或改走 JSON API。
