#!/usr/bin/env python3
"""RAP 功能測試：只送假內容，不讀取任何報告檔案。

用法（在能連上 RAP 的電腦執行，只需 Python 3.9 以上，不必安裝套件）：
    先設定環境變數 RAP_API_KEY，再執行
    python rap_capability_check.py --dry-run     # 只列出要做的測試，不連線
    python rap_capability_check.py --out-dir <repo 外的資料夾>   # 正式測試
輸出：rap_test_raw.jsonl（原始回應）、rap_test_summary.csv（結果）。兩者都不含金鑰。
"""
import argparse, base64, csv, json, os, random, struct, sys, time, urllib.error, urllib.request, zlib

BASE = "https://portal.genai.nchc.org.tw/api/v1"
MODELS = ["Mistral-Large-3-675B-Instruct-2512", "Inkling-2-Small",
          "Nemotron-3-Super-TAIDE-120B-A12B-Chat-2611", "gpt-oss-120b", "gemma-4-31B-it"]
FAKE_REPORT = ("【虛構內容，僅供測試】研究問題：分組討論是否提升期末測驗成績？"
               "本研究以兩班學生為對象，實驗組採分組討論，對照組採講述。"
               "以獨立樣本 t 檢定比較期末測驗成績，t(58) = 2.31，p = .024。")
SCHEMA = {"type": "object", "additionalProperties": False,
          "required": ["has_inferential", "test_name", "answers_rq", "quote"],
          "properties": {"has_inferential": {"type": "boolean"}, "test_name": {"type": "string"},
                         "answers_rq": {"type": "string", "enum": ["yes", "no", "unclear"]},
                         "quote": {"type": "string"}}}
FONT = {"0": "0E11131519110E", "1": "040C040404040E", "2": "0E11010204081F", "3": "1F02040201110E",
        "4": "02060A121F0202", "5": "1F101E0101110E", "6": "0608101E11110E", "7": "1F010204080808",
        "8": "0E11110E11110E", "9": "0E11110F01020C"}


def digits_png(text, scale=16):
    """以點陣字畫出數字，不需要任何影像套件。"""
    width, height = (len(text) * 6 + 1) * scale, 9 * scale
    rows = []
    for y in range(height):
        gy, row = y // scale - 1, bytearray([0])
        for x in range(width):
            gx = x // scale - 1
            ink = False
            if 0 <= gy < 7 and gx >= 0 and gx % 6 < 5 and gx // 6 < len(text):
                bits = int(FONT[text[gx // 6]][gy * 2:gy * 2 + 2], 16)
                ink = bool(bits >> (4 - gx % 6) & 1)
            row.append(0 if ink else 255)
        rows.append(bytes(row))
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(rows))) + chunk(b"IEND", b""))


def call(base, key, model, content, extra=None, timeout=300):
    body = {"model": model, "temperature": 0, "max_tokens": 4000,
            "messages": [{"role": "user", "content": content}], **(extra or {})}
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


def finish(data):
    try:
        return data["choices"][0].get("finish_reason") or ""
    except (KeyError, IndexError, TypeError, AttributeError):
        return ""


def tests(sizes, rng):
    ask = "閱讀以下文字並依格式回答。test_name 填檢定名稱，quote 逐字摘錄檢定結果。\n\n" + FAKE_REPORT
    js = {"response_format": {"type": "json_schema",
                              "json_schema": {"name": "coding", "strict": True, "schema": SCHEMA}}}
    def json_ok(t):
        try:
            d = json.loads(t)
            return (set(d) == set(SCHEMA["required"]) and d["has_inferential"] is True
                    and d["answers_rq"] == "yes" and "t(58) = 2.31" in d["quote"])
        except (ValueError, TypeError):
            return False
    for i in range(3):
        yield f"json_{i + 1}", ask, js, json_ok
    code = "".join(rng.choice("0123456789") for _ in range(5))
    uri = "data:image/png;base64," + base64.b64encode(digits_png(code)).decode()
    yield "image_base64", [{"type": "text", "text": "圖片中有五個數字。只回答這五個數字。"},
                           {"type": "image_url", "image_url": {"url": uri}}], None, lambda t: code in t.replace(" ", "")
    for n in sizes:
        needle = str(rng.randint(100000, 999999))
        filler = "這是一段虛構的填充文字，用來測試長度。"
        half = filler * (n // len(filler) // 2)
        yield (f"long_{n}_chars", half + f"\n測試代碼是 {needle}。\n" + half + "\n\n測試代碼是多少？只回答數字。",
               None, lambda t, k=needle: k in t)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base", default=BASE)
    p.add_argument("--models", nargs="+", default=MODELS)
    p.add_argument("--sizes", nargs="+", type=int, default=[30000, 60000, 120000], help="長文測試的字數")
    p.add_argument("--out-dir", default=".", help="輸出資料夾；請放在 repo 之外")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--sleep", type=float, default=2)
    a = p.parse_args()
    if a.dry_run:
        for m in a.models:
            print(m, "|", ", ".join(t[0] for t in tests(a.sizes, random.Random(1))))
        return
    key = os.environ.get("RAP_API_KEY")
    if not key:
        sys.exit("請先設定環境變數 RAP_API_KEY")
    os.makedirs(a.out_dir, exist_ok=True)
    rows = []
    with open(os.path.join(a.out_dir, "rap_test_raw.jsonl"), "w", encoding="utf-8") as raw:
        for m in a.models:
            answers = []
            for name, content, extra, check in tests(a.sizes, random.Random()):
                status, text, data, sec = call(a.base, key, m, content, extra)
                ok = status == 200 and check(text)
                usage = data.get("usage") or {} if isinstance(data, dict) else {}
                if name.startswith("json_"):
                    answers.append(text if status == 200 else None)
                rows.append({"model": m, "test": name, "status": status, "pass": ok, "seconds": sec,
                             "prompt_tokens": usage.get("prompt_tokens", ""), "finish_reason": finish(data), "answer": text[:200],
                             "error": str(data.get("error", ""))[:200] if isinstance(data, dict) else ""})
                raw.write(json.dumps({"model": m, "test": name, "status": status, "time": time.strftime("%F %T"),
                                      "response": data}, ensure_ascii=False) + "\n")
                raw.flush()
                print(f"{m} | {name} | HTTP {status} | {'通過' if ok else '未通過'}")
                time.sleep(a.sleep)
            same = None not in answers and len(set(answers)) == 1
            rows.append({"model": m, "test": "json_identical_x3", "status": "", "pass": same})
            print(f"{m} | 三次回答完全相同 | {'是' if same else '否'}")
    with open(os.path.join(a.out_dir, "rap_test_summary.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, ["model", "test", "status", "pass", "seconds", "prompt_tokens", "finish_reason", "answer", "error"])
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
