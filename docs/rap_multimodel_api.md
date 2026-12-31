# 國網中心 TAIWAN AI RAP「多模型 API 服務」彙整

整理日期：2026-12-29。來源是官方文件站 `rap-docs.genai.nchc.org.tw`（服務介紹、API、計價各頁）與公開模型清單 `rap.genai.nchc.org.tw/api/public/models`。
文件站與模型清單只能從台灣網路讀取。文件站的 `/docs/` 目錄頁回 403，但個別頁面可讀；sitemap 共 97 頁。另參考本機已有的 RAP 使用筆記（實測結果）。

## 1. 服務是什麼

- RAP 是國研院國網中心的生成式 AI 平台，有三項服務：客製化流程設計前台、**多模型 API 服務**、模型微調與評估。
- 多模型 API 服務由兩層組成：
  - API 代理伺服器（Tier 2）：含 Safety Guard，會過濾輸入與輸出。
  - LLM 推論加速器（Tier 3）：提供開源模型的推論與 embedding。
- 標榜針對台灣繁體中文優化，提供 TAIDE、Llama、Gemma、Mistral 等開源模型。
- 推論硬體除了 Nvidia GPU，也有 Intel／AMD 與國產加速卡；不同硬體計價不同（見第 4 節）。

## 2. 介面

- **與 OpenAI／LiteLLM API 相容**；細部參數依 OpenAI API 文件。不相容 Ollama。
- 認證：HTTP Bearer，以 API Key 作為 token。
- Base URL：文件頁沒有寫出；依本機實測筆記，是 `https://portal.genai.nchc.org.tw/api/v1`。
- 端點：

| 端點 | 用途 | 備註 |
|---|---|---|
| `GET /models` | 列出可用模型 | 可用 `page`、`limit` 分頁；**金鑰過期時仍回 200**，驗金鑰要改送一句極短的 chat |
| `POST /chat/completions` | 對話生成 | `model`、`messages`、`max_tokens`、`temperature`（0–1）、`stream` |
| `POST /completions` | 文字續寫 | |
| `POST /embeddings` | 文字向量 | `input` 可為字串或字串陣列，回傳順序對應輸入 |
| `POST /rerank` | 語義重排 | `query`＋候選文件，依 `relevance_score` 排序；`top_n` 選填 |
| 影像 | 生成、編輯 | 回傳 Base64 |
| 語音 | 轉錄（STT）、語音合成（TTS） | |

- 進階功能（都走 `/chat/completions`）：
  - 推理強度：`extra_body.reasoning_effort`；是否回傳 `reasoning_content` 依模型而定。
  - 工具呼叫（tool calling）。
  - 圖片輸入：圖片網址必須能被模型服務從網路存取。

## 3. 可用模型（公開清單，2026-12-29 共 31 個）

| 類型 | 模型 |
|---|---|
| 聊天 | `gemma-4-31B-it`、`gemma-4-26B-A4B-it`、`gemma-4-E4B-it`、`gpt-oss-120b`、`gpt-oss-20b`、`Llama-3.3-70B-Instruct`、`Llama-3.2-90B-Vision-Instruct`、`Llama-4-Maverick-17B-128E-Instruct-FP8`、`Mistral-Large-3-675B-Instruct-2512`、`NVIDIA-Nemotron-3-Super-120B-A12B`、`NVIDIA-Nemotron-3-Ultra-550B-A55B`、`Nemotron-3-Super-TAIDE-120B-A12B-Chat-2611`、`Gemma-3-TAIDE-12b-Chat-2602`、`Inkling-2-Mini`、`Inkling-2-Small`、`Ergo`、`Muse-Spark-Open-816B-A42B`、`Muse-Glimmer-30B`（僅限內部） |
| 向量 | `bge-m3`、`embeddinggemma-2`、`embeddinggemma-300m`、`granite-embedding-311m-multilingual-r2`、`jina-embeddings-v4-vllm-code` |
| 重排 | `BGE-Reranker-V2-M3` |
| 語音轉文字 | `Breeze-ASR-26`、`whisper-Breeze-ASR-25`、`Taiwan-Tongues-ASR-CE`、`Whisper-Large-V3`、`Whisper-Large-V3-Turbo` |
| 語音合成 | `BreezyVoice` |
| 防護 | `gpt-oss-safeguard-120b` |

- 模型會下架，公告大約只提前一週。程式不要寫死模型名稱，用前先查清單。
- 本機實測（2026-09 至 12 月）：
  - `gemma-4-31B-it`：約 12 萬 token 長文、json_schema、tool calling 都通過，跨日輸出一致，適合當預設。
  - `gemma-4-26B-A4B-it`：跨日出現答案翻轉，需要可重現時不要用。
  - `gpt-oss-120b`：上限 131,072 token，超過回 400。
  - `Muse-*`：目前的金鑰沒有權限。

## 4. 計價（依 token 數）

正式營運牌價，Nvidia 家族為每萬 token 新台幣 0.64 元。Intel／AMD 家族打 6 折（0.384），ASIC／xPU／FPGA 家族打 1 折（0.064）。

特惠費率（以 Nvidia 家族為例，其他家族再照上述折數）：

| 用戶分類 | NTD／萬 token | 折扣 |
|---|---|---|
| 牌價、企業／個人 | 0.64 | 原價 |
| 政府／學研界 | 0.208 | 3.2 折 |
| 國科會計畫 | 0.104 | 1.6 折 |

- 免費試用：體驗期提供新台幣 20,000 元額度。
- 申請流程：
  - 在 iService 註冊、申請計畫並購買額度，之後由 Lightweight Portal 登入使用。
  - 每人一個帳號，同單位的帳號可以加入同一個計畫。
  - 學研單位審核後可先使用，收到發票後一個月內付款。
  - 國科會計畫可在「耗材、物品、圖書及雜項費用」編列「國網中心電腦使用費」。
- 實際費用以入口網站的用量為準。

**規模估算**（假設，未實測）：若每份報告送 2 萬 token（只送方法與結果段落）並取回少量輸出，一萬份約 2 億 token。依學研費率約新台幣 4,200 元，依國科會費率約 2,100 元。送全文的話會高出數倍。

## 5. 資料保護

- **是否用於訓練**：使用手冊的服務介紹頁（`rap-docs.genai.nchc.org.tw/docs/service_intro/home/`，2026-12-30 查閱）在「用戶資料保護」下寫明，多模型 API 等服務保留的操作紀錄（Log）不會用於模型訓練，保存六個月後刪除。
- **不屬於正式條款**：隱私權政策、使用條款（2025.03.25 版）、個人資料使用授權同意書與平台成果授權條款（2025.03.27 版）都沒有這句話。引用時要寫成「使用手冊說明」，不可寫成「條款保證」。
- **原文會被保存**：公開頁面只提到「操作紀錄」，但官方 2026-09-18 書面回覆說明 **prompt 與回應原文保存六個月**。因此一律當作送出的原文會被保存。
- 公開頁面沒有說明「操作紀錄」是否包含 prompt 與回應原文，所以「不用於訓練」能否適用於原文，仍以國網中心的書面確認為準。
- 送出未公開資料或他人個人資料之前，必須先取得計畫主持人同意。
- Safety Guard 會過濾輸入與輸出，可能影響回應。

## 6. 對本計畫的意涵

- 研究規範規定，LLM 只能當第三位編碼員，不能取代兩位人工編碼員。RAP 可作為這個角色的候選，也可用於 PreCheck 類的交叉檢核。
- 成果報告本身是公開文件，但送出的內容不可含主持人姓名等欄位。送任何未公開的文稿或資料之前，要先經 PI 同意。
- 要可重現的話：
  - 固定 `temperature=0` 與模型版本，並記錄模型名稱與呼叫日期。
  - 優先用 `gemma-4-31B-it`，避免使用有跨日翻轉的模型。
  - 因為模型會下架，要保存每次呼叫的原始回應。
- 金鑰從環境變數 `RAP_API_KEY` 讀取，不寫進 repo。
