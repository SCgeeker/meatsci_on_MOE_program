#!/usr/bin/env python3
"""不顯著結果「五類分法」的 RAP 模型測試：只送本檔內的虛構中文例句，不讀取任何報告檔案。

判準草案見 docs/nonsig_claim_forms_zh_draft.md。五類分法改寫自 metacheck 開發版的 stat_p_nonsig
（https://github.com/scienceverse/metacheck，AGPL-3；這裡只借用分類概念，判準、提示詞與例句為自行撰寫）。
這是初步測試：例句是為了判準寫的，比真實報告整齊，結果不能當成模型在真實報告上的正確率。
與 issue #3 的 rap_capability_check_v2.py 無關，輸出請放在不同的資料夾。

用法（需要環境變數 RAP_API_KEY；Python 3.9 以上，不必安裝套件）：
    python analysis/nonsig_forms_rap_check.py --dry-run
    python analysis/nonsig_forms_rap_check.py --out-dir <repo 與同步範圍之外的新資料夾>
輸出：nonsig_raw.jsonl（完整回應）、nonsig_items.csv（逐題）、nonsig_summary.md（彙總，可貼到 issue）。都不含金鑰。
"""
import argparse, csv, json, os, re, sys, time, urllib.error, urllib.request
from collections import Counter, defaultdict

BASE = "https://portal.genai.nchc.org.tw/api/v1"
MODELS = ["Mistral-Large-3-675B-Instruct-2512", "Inkling-2-Small",
          "Nemotron-3-Super-TAIDE-120B-A12B-Chat-2611", "gpt-oss-120b", "gemma-4-31B-it"]
FORMS = ["significance", "not_found", "absence", "conclusion", "none"]
MISREAD = {"not_found", "absence", "conclusion"}
PROMPT_VERSION = "zh-0.1"
PROMPT = """你要判讀一句虛構的研究報告文字，看作者怎麼描述「不顯著」的統計結果（p 大於 .05）。

只判斷句中不顯著的那個結果。句中若有好幾個不顯著的結果，分別判斷後回答最嚴重的一類，嚴重程度由高到低是：conclusion、absence、not_found、significance、none。

五個類別：
- significance：敘述保留了統計顯著性的字眼，例如「未達顯著」「沒有顯著差異」「不顯著」「未達統計顯著水準」。這是正確的寫法。
- not_found：說研究、分析或檢定「沒有發現」「未顯示」「沒有觀察到」「看不出」差異或效果，而且沒有顯著性的字眼。
- absence：直接說沒有差異、沒有效果、沒有影響、沒有改變，或說兩組相同、相當、一致，而且沒有顯著性的字眼。
- conclusion：根據這個不顯著的結果再推出一個結論，而這個結論要成立，必須是真的沒有差異或沒有效果。常接在「顯示」「可見」「表示」「因此」「證實」之後，例如「可見兩班起始能力相同」「顯示此教學法無效」「表示變異數相等」。即使前半句寫了「未達顯著」，只要後面有這種結論，就是 conclusion。
- none：只列出數字，沒有對這個結果下任何敘述。

「顯著」必須是在說統計顯著性才算顯著性的字眼。另一個結果的「顯著」不能讓這個結果的敘述變成 significance。

回答兩個欄位：
- quote：逐字摘錄決定類別的那幾個字，必須與原句完全相同，不要改寫。
- claim_form：五個類別之一。

句子：
"""
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["quote", "claim_form"],
          "properties": {"quote": {"type": "string"}, "claim_form": {"type": "string", "enum": FORMS}}}
# 題號、類型（core：判準明確；boundary：判準本身待 PI 決定，暫定答案只供參考，分開計分）、句子、答案
ITEMS = [
    ("s1", "core", "兩組後測成績未達顯著差異（t(58) = 1.02，p = .312）。", "significance"),
    ("s2", "core", "實驗組與對照組在學習動機上的差異未達統計顯著水準（p = .21）。", "significance"),
    ("s3", "core", "前後測差異不顯著，t(40) = 0.95，p = .348。", "significance"),
    ("s4", "core", "性別的主要效果未達顯著，F(1, 76) = 0.44，p = .509。", "significance"),
    ("s5", "core", "兩班的期末成績沒有顯著差異（p > .05）。", "significance"),
    ("s6", "core", "實驗組的進步幅度雖高於對照組，但未達顯著（p = .08）。", "significance"),
    ("f1", "core", "本研究未發現兩組在批判思考上有差異（p = .27）。", "not_found"),
    ("f2", "core", "分析結果並未顯示教學法對出席率有影響，F(1, 60) = 1.10，p = .299。", "not_found"),
    ("f3", "core", "資料中沒有觀察到前後測自我效能的改變（t(35) = 0.71，p = .482）。", "not_found"),
    ("f4", "core", "檢定結果看不出兩種教材在測驗成績上的差別（p = .44）。", "not_found"),
    ("a1", "core", "兩組後測成績沒有差異（t(58) = 1.02，p = .312）。", "absence"),
    ("a2", "core", "翻轉教學對學習動機沒有影響（p = .35）。", "absence"),
    ("a3", "core", "男女學生的學習滿意度相同（t(88) = 0.31，p = .757）。", "absence"),
    ("a4", "core", "兩班的前測成績相當（p = .62）。", "absence"),
    ("a5", "core", "教學介入後學生的焦慮程度並無改變，t(29) = 0.52，p = .607。", "absence"),
    ("c1", "core", "兩班前測成績未達顯著差異（p = .62），可見兩班起始能力相同。", "conclusion"),
    ("c2", "core", "後測成績的差異未達顯著（p = .41），顯示此教學法無效。", "conclusion"),
    ("c3", "core", "實驗組與對照組的學習動機沒有顯著差異（p = .33），因此本課程設計不會影響學習動機。", "conclusion"),
    ("c4", "core", "Levene 檢定未達顯著（p = .28），表示兩組變異數相等。", "conclusion"),
    ("c5", "core", "兩組流失率的差異不顯著（p = .56），證實流失並未造成偏誤。", "conclusion"),
    ("n1", "core", "實驗組平均 78.4 分，對照組平均 76.9 分（t(58) = 0.88，p = .382）。", "none"),
    ("n2", "core", "表 3 列出各分量表的檢定結果，其中自我效能 t(40) = 1.12，p = .269。", "none"),
    ("n3", "core", "學習投入的前後測平均分別為 3.82 與 3.91，p = .21。", "none"),
    ("m1", "core", "成就測驗的差異達顯著（p = .01），但學習動機則沒有差異（p = .38）。", "absence"),
    ("m2", "core", "成就測驗的差異達顯著（p = .01），學習動機則未達顯著（p = .38）。", "significance"),
    ("m3", "core", "兩組在知識測驗上未達顯著差異（p = .30），技能測驗也維持不變（p = .40）。", "absence"),
    ("b1", "boundary", "兩組在合作能力上無明顯差異（p = .18）。", "absence"),
    ("b2", "boundary", "兩班後測成績差異不大（p = .40）。", "absence"),
    ("b3", "boundary", "兩組前測成績經檢定為同質（p = .62）。", "absence"),
]


def call(base, key, model, content, timeout=300):
    body = {"model": model, "temperature": 0, "max_tokens": 4000,
            "messages": [{"role": "user", "content": content}],
            "response_format": {"type": "json_schema", "json_schema": {"name": "nonsig", "strict": True, "schema": SCHEMA}}}
    req = urllib.request.Request(base + "/chat/completions", json.dumps(body).encode(),
                                 {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    start = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            status, data = r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        status, data = e.code, {"error": e.read().decode("utf-8", "replace")[:2000]}
    except Exception as e:  # 連線中斷、逾時或回應不是 JSON
        status, data = 0, {"error": repr(e)}
    text = ""
    if status == 200:
        try:
            text = data["choices"][0]["message"].get("content") or ""
        except (KeyError, IndexError, TypeError):
            pass
    return status, text.strip(), data, round(time.time() - start, 1)


def parse(text, sentence):
    """回傳（類別或空字串, 摘錄是否逐字出現在原句）。"""
    try:
        d = json.loads(text)
        form = d["claim_form"] if d["claim_form"] in FORMS else ""
        quote = re.sub(r"\s", "", d["quote"]).strip("「」。")
        return form, bool(quote) and quote in re.sub(r"\s", "", sentence)
    except (ValueError, TypeError, KeyError, AttributeError):
        return "", False


def summarise(rows):
    """rows：逐次呼叫的結果。回傳可貼到公開 issue 的 Markdown（只有題號與數字，例句本來就是虛構的）。"""
    out = [f"提示詞版本 {PROMPT_VERSION}；core {sum(t == 'core' for _, t, _, _ in ITEMS)} 題、boundary {sum(t == 'boundary' for _, t, _, _ in ITEMS)} 題。", "",
           "| 模型 | 有效回答 | core 五類正確 | core 二分正確 | 摘錄逐字 | 兩次相同 | boundary 與暫定答案相同 |", "|---|---|---|---|---|---|---|"]
    by = defaultdict(list)
    for r in rows:
        by[r["model"]].append(r)
    frac = lambda a, b: f"{a}/{b}" if b else "—"  # noqa: E731
    for m, rs in by.items():
        valid = [r for r in rs if r["form"]]
        core = [r for r in valid if r["type"] == "core"]
        bnd = [r for r in valid if r["type"] == "boundary"]
        pairs = defaultdict(list)
        for r in rs:
            pairs[r["item"]].append(r["form"])
        same = [v for v in pairs.values() if len(v) > 1]
        out.append(f"| {m} | {frac(len(valid), len(rs))} | {frac(sum(r['form'] == r['gold'] for r in core), len(core))} | "
                   f"{frac(sum((r['form'] in MISREAD) == (r['gold'] in MISREAD) for r in core), len(core))} | "
                   f"{frac(sum(r['quote_ok'] for r in valid), len(valid))} | {frac(sum(len(set(v)) == 1 for v in same), len(same))} | "
                   f"{frac(sum(r['form'] == r['gold'] for r in bnd), len(bnd))} |")
    out += ["", "各類別的錯誤（答案 → 模型回答：次數，全部模型合計，只列 core）："]
    conf = Counter((r["gold"], r["form"] or "無效") for r in rows if r["type"] == "core" and r["form"] != r["gold"])
    out += [f"- {g} → {f}：{n}" for (g, f), n in sorted(conf.items(), key=lambda x: -x[1])] or ["- 無"]
    hard = Counter(r["item"] for r in rows if r["form"] != r["gold"])
    out += ["", "答錯次數最多的題目：" + ("、".join(f"{i}（{n}）" for i, n in hard.most_common(8)) or "無")]
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir")
    ap.add_argument("--base", default=BASE)
    ap.add_argument("--models", nargs="*", default=MODELS)
    ap.add_argument("--repeats", type=int, default=2)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    n = len(a.models) * len(ITEMS) * a.repeats
    chars = sum(len(PROMPT) + len(s) for _, _, s, _ in ITEMS) * len(a.models) * a.repeats
    if a.dry_run:
        print(f"將送出 {n} 次呼叫（{len(a.models)} 個模型 × {len(ITEMS)} 題 × {a.repeats} 次），輸入約 {chars} 字。未送出任何內容。")
        return
    key = os.environ.get("RAP_API_KEY")
    if not key or not a.out_dir:
        sys.exit("需要環境變數 RAP_API_KEY 與 --out-dir。")
    os.makedirs(a.out_dir, exist_ok=False)  # 不覆蓋舊結果
    rows = []
    with open(os.path.join(a.out_dir, "nonsig_raw.jsonl"), "w", encoding="utf-8") as raw:
        for model in a.models:
            for rep in range(1, a.repeats + 1):
                for item, typ, sentence, gold in ITEMS:
                    status, text, data, secs = call(a.base, key, model, PROMPT + sentence)
                    form, quote_ok = parse(text, sentence)
                    rows.append({"model": model, "rep": rep, "item": item, "type": typ, "gold": gold, "status": status,
                                 "form": form, "quote_ok": int(quote_ok), "correct": int(form == gold), "seconds": secs})
                    raw.write(json.dumps({**rows[-1], "prompt_version": PROMPT_VERSION, "response": data}, ensure_ascii=False) + "\n")
                    raw.flush()
            print(model, "完成", file=sys.stderr)
    with open(os.path.join(a.out_dir, "nonsig_items.csv"), "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    md = summarise(rows)
    with open(os.path.join(a.out_dir, "nonsig_summary.md"), "w", encoding="utf-8") as fh:
        fh.write(md + "\n")
    print(md)


if __name__ == "__main__":
    main()
