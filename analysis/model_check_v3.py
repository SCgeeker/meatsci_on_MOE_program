#!/usr/bin/env python3
"""候選編碼模型的功能測試第三版：加入 Gemini，並補測 RAP 模型。只送虛構內容，不讀取任何報告檔案。

  --provider gemini：第二版全部項目，加上補測項目；若資料夾內有 nonsig_forms_rap_check.py，也跑五類分法（core 26 題各 2 次）
  --provider rap   ：只跑補測項目

補測項目（第二版留下的疑問）：
  rq_*     九題「檢定是否對應研究問題」，各 2 次。第二版只有一題沒寫研究問題，Mistral 答錯，一題不足以判斷。
  page_*   讀一張虛構的統計表頁面（assets/fake_table_page.png），各 3 次。比讀五個數字更接近實際用途。
  digits_* 三張數字圖片，0 不加斜線。第二版的 0 有斜線，四次錯誤都是把 0 看成別的數字。

用法（Python 3.9 以上，不必安裝套件；金鑰只從環境變數讀取，不會寫入輸出）：
  python analysis/model_check_v3.py --provider gemini --dry-run
  python analysis/model_check_v3.py --provider gemini --check-model        # 只查金鑰能否使用該模型，不送內容
  python analysis/model_check_v3.py --provider gemini --out-dir <repo 外的新資料夾>      # GEMINI_API_KEY
  python analysis/model_check_v3.py --provider rap --out-dir <另一個 repo 外的新資料夾>  # RAP_API_KEY
輸出：raw.jsonl（完整回應）、items.csv（逐題）、summary.md（只有題號與數字，可貼到 issue）。

Gemini 的請求一律帶 "store": false：2026-10-26 之後建立的付費專案預設會儲存 generateContent 的請求
（https://ai.google.dev/gemini-api/docs/logs-datasets）。不設 temperature：Gemini 4 會忽略它。
"""
import argparse, base64, csv, json, os, random, re, sys, time, urllib.error, urllib.request
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rap_capability_check_v2 as v2  # noqa: E402

GEMINI = "https://generativelanguage.googleapis.com/v1beta"
MODELS = {"gemini": ["gemini-4-carbon"],
          "rap": ["Mistral-Large-3-675B-Instruct-2512", "Inkling-2-Small", "gpt-oss-120b", "gemma-4-31B-it"]}
KEY_ENV = {"gemini": "GEMINI_API_KEY", "rap": "RAP_API_KEY"}
RQ_CASES = [  # 名稱、內容、答案（has_inferential 都是 true）
    ("none_1", "本課程將專題導向學習融入行銷課程。學期初與學期末各施測一次批判思考量表。成對樣本 t 檢定顯示，後測得分高於前測，t(52) = 2.64，p = .011。", "no_rq_stated"),
    ("none_2", "本計畫的目標是發展一套虛擬實境教材，並在兩個班級試用。獨立樣本 t 檢定顯示，使用教材的班級測驗成績較高，t(71) = 2.25，p = .028。", "no_rq_stated"),
    ("none_3", "近年學生缺課情形嚴重，教師因此調整評分方式。單因子變異數分析顯示，三個班級的出席率有顯著差異，F(2, 117) = 4.31，p = .016。", "no_rq_stated"),
    ("no_1", "研究問題：線上討論是否提升學生的寫作能力？本研究比較不同年級學生的上網時數，單因子變異數分析顯示有顯著差異，F(3, 96) = 3.55，p = .017。", "no"),
    ("no_2", "研究問題：實作課程能否增進學生的問題解決能力？期末以獨立樣本 t 檢定比較住校生與通勤生的學習壓力，t(80) = 1.12，p = .266。", "no"),
    ("no_3", "研究問題：同儕教學是否提升微積分成績？本研究分析性別與選課動機的關係，卡方檢定達顯著，χ²(1, N = 90) = 5.02，p = .025。", "no"),
    ("yes_1", "本研究想了解：採用案例教學後，學生的法律推理測驗分數是否提高？成對樣本 t 檢定顯示前後測沒有顯著差異，t(33) = 1.20，p = .239。", "yes"),
    ("yes_2", "研究問題：預習影片的觀看次數能否預測期中考成績？簡單迴歸分析顯示，觀看次數能預測成績，β = .34，p = .004。", "yes"),
    ("yes_3", "研究問題：兩種分組方式的學生，口語表達成績是否不同？獨立樣本 t 檢定顯示，異質分組的成績較高，t(64) = 2.02，p = .048。", "yes"),
]
PAGE_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["scale", "t", "p", "d"],
               "properties": {k: {"type": "string"} for k in ("scale", "t", "p", "d")}}
PAGE_ASK = "圖片是一頁虛構的研究成果。找出後測與前測差異「未達顯著」且 p 值最大的量表，依表格原樣填寫量表名稱、t、p 與 d。"
PAGE_ANSWER = {"scale": "合作態度", "t": "0.86", "p": ".394", "d": "0.13"}


def fmt(schema, name="coding"):
    return {"response_format": {"type": "json_schema", "json_schema": {"name": name, "strict": True, "schema": schema}}}


def png(data):
    return {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(data).decode()}}


def rq_ok(answer, text):
    def ok(t):
        try:
            d = json.loads(t)
            quote = re.sub(r"\s", "", d["quote"]).strip("「」。")
            return d["has_inferential"] is True and d["answers_rq"] == answer and bool(quote) and quote in re.sub(r"\s", "", text)
        except (ValueError, TypeError, KeyError, AttributeError):
            return False
    return ok


def page_ok(t):
    try:
        d = json.loads(t)
        return d["scale"].strip() == PAGE_ANSWER["scale"] and all(abs(float(d[k]) - float(PAGE_ANSWER[k])) < 1e-9 for k in "tpd")
    except (ValueError, TypeError, KeyError, AttributeError):
        return False


def extra_tests(rng):
    for i in (1, 2):
        for name, text, ans in RQ_CASES:
            yield f"rq_{name}_{i}", v2.CASE_RULES + text, fmt(v2.CASE_SCHEMA), rq_ok(ans, text), ans
    page = png((HERE / "assets" / "fake_table_page.png").read_bytes())
    for i in range(3):
        yield f"page_{i + 1}", [{"type": "text", "text": PAGE_ASK}, page], {**fmt(PAGE_SCHEMA), "max_tokens": 16000}, page_ok, "/".join(PAGE_ANSWER.values())
    for i in range(3):
        code = "0" + "".join(rng.choice("0123456789") for _ in range(4))  # 每張至少有一個 0
        keep, v2.FONT["0"] = v2.FONT["0"], "0E11111111110E"
        try:
            img = png(v2.digits_png(code))
        finally:
            v2.FONT["0"] = keep
        yield (f"digits_{i + 1}", [{"type": "text", "text": "圖片中有五個數字。只回答這五個數字。"}, img], {"max_tokens": 16000},
               lambda t, c=code: re.sub(r"[^0-9]", "", t) == c, code)


def nonsig_tests():
    try:
        import nonsig_forms_rap_check as ns
    except ImportError:
        return
    for i in (1, 2):
        for no, kind, text, ans in ns.ITEMS:
            if kind == "core":
                def ok(t, ans=ans):
                    try:
                        return json.loads(t)["claim_form"] == ans
                    except (ValueError, TypeError, KeyError):
                        return False
                yield f"nonsig_{no}_{i}", ns.PROMPT + text, fmt(ns.SCHEMA), ok, ans


def all_tests(provider, sizes, rng):
    if provider == "gemini":
        yield from v2.tests(sizes, rng)
        yield from nonsig_tests()
    yield from extra_tests(rng)


# --------------------------------------------------------------------------- Gemini
def gemini_body(content, extra):
    """把 OpenAI 格式的測試項目轉成 generateContent 的請求。長度上限包含思考，所以固定用 16000 以上。"""
    parts = []
    for c in [{"type": "text", "text": content}] if isinstance(content, str) else content:
        if c["type"] == "text":
            parts.append({"text": c["text"]})
        else:
            mime, data = re.fullmatch(r"data:([^;]+);base64,(.+)", c["image_url"]["url"]).groups()
            parts.append({"inline_data": {"mime_type": mime, "data": data}})
    cfg = {"maxOutputTokens": max(16000, (extra or {}).get("max_tokens", 0))}
    if rf := (extra or {}).get("response_format"):
        cfg["responseFormat"] = {"text": {"mimeType": "APPLICATION_JSON", "schema": rf["json_schema"]["schema"]}}
    return {"contents": [{"role": "user", "parts": parts}], "generationConfig": cfg, "store": False}


def http(url, key, body=None, timeout=600):
    req = urllib.request.Request(url, json.dumps(body).encode() if body else None,
                                 {"x-goog-api-key": key, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, {"error": e.read().decode("utf-8", "replace")[:2000]}
    except Exception as e:  # 連線中斷、逾時或回應不是 JSON
        return 0, {"error": repr(e)}


def call_gemini(base, key, model, content, extra=None):
    start = time.time()
    status, data = http(f"{base}/models/{model}:generateContent", key, gemini_body(content, extra))
    text, reason = "", ""
    if status == 200:
        cand = (data.get("candidates") or [{}])[0]
        text = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts") or [] if not p.get("thought"))
        reason = cand.get("finishReason") or str(data.get("promptFeedback") or "")[:100]
    u = data.get("usageMetadata") or {}
    return status, text.strip(), data, round(time.time() - start, 1), reason, u.get("promptTokenCount", ""), \
        (u.get("candidatesTokenCount") or 0) + (u.get("thoughtsTokenCount") or 0)


def call_rap(base, key, model, content, extra=None):
    status, text, data, sec = v2.call(base, key, model, content, extra)
    u = (data.get("usage") or {}) if isinstance(data, dict) else {}
    return status, text, data, sec, v2.finish(data), u.get("prompt_tokens", ""), u.get("completion_tokens", 0)


def summary(rows, provider):
    group = lambda t: t.rsplit("_", 1)[0] if t.startswith("long_") else t.split("_")[0]
    groups = list(dict.fromkeys(group(r["test"]) for r in rows))
    out = [f"測試版本 v3，provider：{provider}", "", "| 模型 | " + " | ".join(groups) + " | json 三次相同 | rq 兩次相同 | 輸入 token | 輸出 token |",
           "|" + "---|" * (len(groups) + 5)]
    wrong = []
    for m in dict.fromkeys(r["model"] for r in rows):
        mine = [r for r in rows if r["model"] == m]
        cells = [f"{sum(r['pass'] for r in g)}/{len(g)}" for x in groups for g in [[r for r in mine if group(r["test"]) == x]]]
        js = [r["answer"] for r in mine if r["test"].startswith("json_")]
        pair = defaultdict(list)
        for r in mine:
            if r["test"].startswith("rq_"):
                pair[r["test"].rsplit("_", 1)[0]].append(r["label"])
        same = f"{sum(len(set(v)) == 1 and v[0] != '' for v in pair.values())}/{len(pair)}"
        out.append(f"| {m} | " + " | ".join(cells) + f" | {'—' if not js else '是' if len(set(js)) == 1 and js[0] else '否'} | {same} | "
                   f"{sum(int(r['prompt_tokens'] or 0) for r in mine)} | {sum(int(r['output_tokens'] or 0) for r in mine)} |")
        wrong += [f"- {m}｜{r['test']}｜HTTP {r['status']}｜{r['finish_reason']}｜預期 {r['expected']}｜回答 {r['label'] or r['answer'][:40] or '（空白）'}"
                  for r in mine if not r["pass"]]
    return "\n".join(out + ["", "未通過：" if wrong else "全部通過。", *wrong]) + "\n"


def label(text):
    """結構化回答中的類別；用於判斷兩次是否相同。"""
    try:
        d = json.loads(text)
        return str(d.get("answers_rq") or d.get("claim_form") or "")
    except (ValueError, AttributeError):
        return ""


def main():
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--provider", choices=["gemini", "rap"], required=True)
    p.add_argument("--models", nargs="+")
    p.add_argument("--base")
    p.add_argument("--sizes", nargs="+", type=int, default=[60000, 120000], help="長文測試的字數（只用於 gemini）")
    p.add_argument("--out-dir", type=Path)
    p.add_argument("--check-model", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--sleep", type=float, default=2)
    a = p.parse_args()
    models = a.models or MODELS[a.provider]
    base = a.base or (GEMINI if a.provider == "gemini" else v2.BASE)
    if a.dry_run:
        names = [t[0] for t in all_tests(a.provider, a.sizes, random.Random(1))]
        print(f"{len(models)} 個模型 × {len(names)} 題 = {len(models) * len(names)} 次呼叫：{', '.join(models)}\n{', '.join(names)}")
        return
    key = os.environ.get(KEY_ENV[a.provider])
    if not key:
        sys.exit(f"請先設定環境變數 {KEY_ENV[a.provider]}")
    if a.check_model:
        if a.provider != "gemini":
            sys.exit("--check-model 只用於 gemini")
        for m in models:
            status, d = http(f"{base}/models/{m}", key, timeout=60)
            print(m, f"HTTP {status}", {k: d.get(k) for k in ("version", "inputTokenLimit", "outputTokenLimit", "supportedGenerationMethods")}
                  if status == 200 else d.get("error"))
        return
    if not a.out_dir:
        sys.exit("請用 --out-dir 指定 repo 外的新資料夾")
    if a.out_dir.exists():
        sys.exit("資料夾已存在，請換一個；不覆蓋舊結果")
    a.out_dir.mkdir(parents=True)
    call, rows = call_gemini if a.provider == "gemini" else call_rap, []
    with (a.out_dir / "raw.jsonl").open("w", encoding="utf-8") as raw:
        for m in models:
            for name, content, extra, check, expected in all_tests(a.provider, a.sizes, random.Random()):
                status, text, data, sec, reason, n_in, n_out = call(base, key, m, content, extra)
                ok = status == 200 and bool(check(text))
                rows.append({"model": m, "test": name, "status": status, "pass": ok, "seconds": sec, "prompt_tokens": n_in, "output_tokens": n_out,
                             "finish_reason": reason, "expected": expected, "label": label(text), "answer": text[:300]})
                raw.write(json.dumps({"model": m, "test": name, "expected": expected, "status": status, "time": time.strftime("%F %T"),
                                      "response": data}, ensure_ascii=False) + "\n")
                raw.flush()
                print(f"{m} | {name} | HTTP {status} | {'通過' if ok else '未通過'}")
                if status in (401, 403, 404):
                    print("金鑰或模型無法使用，跳過這個模型。", data.get("error", "") if isinstance(data, dict) else "")
                    break
                time.sleep(a.sleep)
    with (a.out_dir / "items.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    text = summary(rows, a.provider)
    (a.out_dir / "summary.md").write_text(text, encoding="utf-8")
    print("\n" + text)


if __name__ == "__main__":
    main()
