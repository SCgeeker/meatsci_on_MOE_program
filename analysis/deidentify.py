#!/usr/bin/env python3
"""
產生送給 AI 編碼模型的去識別文字檔。只在 office 本機執行；本程式不連網，也不會送出任何內容。

  # 1. 產生去識別文字、檢查頁面與檢查表（試編 60 份的盲評 PDF）
  uv run python analysis/deidentify.py run --pdf-dir data/pdfs_pilot_blind --key data/pilot_key.csv --out-dir data/deid_pilot
  # 2. 人工逐份看 local/review/index.html，在 local/review.csv 填
  #    pi_leak_1_0（1＝有外洩、0＝沒有）、decision（通過／不通過）與 checked_by
  #    要補遮、還原或刪頁時，寫進 local/overrides.csv 後重跑第 1 步；內容有變的報告須重新檢查
  # 3. 只有「通過」、pi_leak_1_0 為 0 且內容未變的檔案會放進 release/，之後只能送出 release/ 內的檔案
  uv run python analysis/deidentify.py release --out-dir data/deid_pilot

輸出（out-dir 必須是 data/deid_* 或 repo 之外，不進 git）：
  local/text/<代碼>.txt   去識別文字；行首標示 PDF 頁碼
  local/review/           人工檢查頁面，含被遮蔽的原文，不可外傳
  local/review.csv        檢查表
  diag.csv                每份的結構數字與提示，不含姓名與原文，可用來回報問題
  local/map.csv           代碼與報告 id 的對照，不可外傳
  local/overrides.csv     人工修正：code, action, value
      mask 補遮的字串；keep 不要遮的字串；drop_page 頁碼；drop_lines 頁碼:起行-迄行（檢查頁面上的行號）；
      restore_lines 還原自動刪除的行，格式同 drop_lines
  release/                檢查通過、可送出的檔案與 manifest.csv

處理範圍（PI 2026-12-30 決定）：刪除封面與參考文獻；遮蔽主持人與協同主持人姓名、學校、系所、計畫編號、聯絡資料、學生個資。
做不到的事：
  - 提示只是輔助。沒有提示的報告仍可能有外洩，所以每一份都要人工看過。
  - 題目、課程名稱與獨特用語仍可能讓人找回原報告，所以不是匿名資料。
  - 找不到清單以外、也沒有稱謂的人名，以及封面未列的英文名字；內文單獨出現的英文姓氏只會標成藍底。這些要靠人工檢查。
  - 只產生文字。頁面影像與圖片中的文字不處理，也不輸出。
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import re
import secrets
import subprocess
import sys
import unicodedata
from collections import Counter
from datetime import date
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from method_screen import CODE_RE, END_HEAD, NUM, STAT_RE  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
VERSION = "0.2.1"
CJK = "一-鿿"
PB = "\f"  # 頁界

COVER_FIELDS = re.compile(r"(?:計畫|計劃)主持人|(?:協同|共同)主持人|執行機構|(?:核定|計畫)編號|Project\s*Number|公開日期|繳交報告日期|執行期間|學門專案分類")
BODY_HEAD = re.compile(r"(?m)^[ \t]*(?:" + NUM + r")?(?:中\s*文\s*)?(?:摘\s*要|研究動機|前言|緒論|目\s*[錄次]|AI\s*使用聲明|本文)")
APPENDIX = re.compile(r"(?m)^[ \t]*(?:" + NUM + r")?(?:附\s*[件錄]|Appendi(?:x|ces))")
YEAR = r"(?:19|20)\d{2}[a-z]?"
# 參考文獻標題須獨占一行；寫法比 method_screen 的 REF_HEAD 寬（該檔已凍結），因為這裡另外檢查標題後面是不是書目
REFS_LINE = re.compile(r"(?mi)^[ \t【\[〔《<]*(?:" + NUM + r"|[一二三四五六七八九十壹貳參肆伍陸柒捌玖拾]+[ \t]+|[IVX]+[.、 ]\s*)?"
                       r"(?:參[ \t]*考[ \t]*(?:文[ \t]*獻|資[ \t]*料|書[ \t]*目|書[ \t]*籍|著[ \t]*作)|引[ \t]*用[ \t]*(?:文[ \t]*獻|書[ \t]*目)|參引文獻|References?|Bibliography)"
                       r"(?:[ \t]*[與及和、/][^\n]{1,8})?(?:[ \t]*[(（][^)）\n]{0,30}[)）])?(?:[ \t]*References?)?[ \t】\]〕》>:：]*(?:[.…·\- \t]*\d{1,3})?[ \t]*$")
ENTRY = re.compile("|".join((  # 一行書目的特徵；內文的（作者，2015）不符合
    r"[（(]\s*(?:民國?\s*)?(?:" + YEAR + r"|\d{2,3})(?:\s*[,，年][^)）\n]{0,15})?\s*[)）]\s*[.。．:：]",
    r"^\s*\[?\d{1,3}[\].、][^\n]*(?<!\d)" + YEAR + r"(?!\d)",
    r"^\s*[^\s,，、]{2,30}[,，、]\s*" + YEAR + r"\s*[,，.。]",
    r"doi\.org|doi\s*:|Retrieved|取自|(?<!\d)\d{1,3}\s*[(（]\d{1,3}[)）]\s*[,，:：]\s*\d+|\bpp?\.\s*\d+")), re.I)
MAX_REF_SHARE = 0.45  # 參考文獻占內文的比例超過此值就不刪

SURNAMES = ("陳林黃張李王吳劉蔡楊許鄭謝郭洪曾邱廖賴徐周葉蘇莊呂江何蕭羅高潘簡朱鍾彭游詹胡施沈余盧梁趙顏柯翁魏孫戴"
            "范方宋鄧杜傅侯曹薛丁卓馬董唐藍馮姚石蔣歐阮温溫紀連湯康田姜白涂尤巫韓龔嚴袁鐘黎金童陸夏柳凃邵錢伍倪")
TITLES = "老師|教師|教授|副教授|助理教授|講師|博士|醫師|同學|學生|女士|先生|小姐|主任|院長|校長|助教|助理"
PERSON_TITLES = "老師|教授|副教授|助理教授|講師|博士|主任|院長|所長"
LABELS = ("研究者|研究人員|研究主持人|計畫主持人|計劃主持人|協同主持人|共同主持人|主持人|授課教師|授課老師|任課教師|任課老師|指導教師|指導老師|指導教授|"
          "聯絡人|聯絡教師|撰寫人|報告人|作者|姓名")
CLOSING = "敬上|敬啟|謹啟|謹上|敬邀|啟"
NOT_NAME = set("的多年級系位班組課教學生各全不與和及或在是有等於對中高低上下程度性化法式者員師校院專業")
PII = [  # 依序比對；標籤 → 規則
    ("電子郵件", re.compile(r"[A-Za-z0-9._%+-]+\s?@\s?[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")),
    ("網址", re.compile(r"(?:https?://|www\.)[A-Za-z0-9\-._~:/?#\[\]@!$&'()*+,;=%]+", re.I)),
    ("計畫編號", CODE_RE),
    ("計畫編號", re.compile(r"(?<![A-Za-z0-9])P[A-Z]{1,4}\d{6,7}(?!\d)")),
    ("計畫編號", re.compile(r"(?<=編號)([^\n:：]{0,20}[:：]?\s*)(\d{3}-\d{2}-[A-Z]{2}-\d{3}-\d{2})")),
    ("審查編號", re.compile(r"(?:IRB|REC|倫理)[^。\n]{0,30}?(?:編號|案號|No\.?)\s*[:：為]?\s*(?P<v>[A-Za-z0-9][A-Za-z0-9\-/]{4,})", re.I)),
    ("身分證號", re.compile(r"(?<![A-Za-z0-9])[A-Z][12]\d{8}(?!\d)")),
    ("學號", re.compile(r"學號\s*[:：為]?\s*(?P<v>[A-Za-z]?\d{5,10})(?!\d)")),
    ("學號", re.compile(r"(?<![A-Za-z0-9])[A-Z]\d{7,9}(?!\d)")),
    ("電話", re.compile(r"(?<![\d.\-])(?:\+?886[-\s]?\d{1,2}[-\s]?|[（(]0\d{1,2}[)）]\s?|0\d{1,2}-)\d{3,4}[-\s]?\d{3,4}(?![\d.])"
                      r"(?:\s*(?:分機|轉|ext\.?|#)\s*\d{2,5})?", re.I)),
    ("電話", re.compile(r"(?<![\d.\-])09\d{2}[-\s]?\d{3}[-\s]?\d{3}(?![\d.])")),
    ("學校", re.compile(r"(?:國立|私立|市立|縣立)(?!科技大學)(?:(?![或及與和、]|大學)[" + CJK + r"]){2,10}?(?:大學|學院|專科學校|高中|高職|高級中學|國中|國民中學|國小|國民小學)")),
    ("學校", re.compile(r"(?:National\s+)?(?:[A-Z][A-Za-z\-]+\s+){1,5}University(?:\s+of(?:\s+[A-Z][A-Za-z\-]+){1,5})?|University\s+of(?:\s+[A-Z][A-Za-z\-]+){1,4}")),
    ("人名", re.compile(rf"[{SURNAMES}][{CJK}]{{2}}(?=\s?(?:{TITLES}))")),
    ("人名", re.compile(rf"(?:{LABELS})\s*[:：]\s*(?P<v>[{SURNAMES}][{CJK}]{{1,2}})(?=[^{CJK}]|$|{TITLES}|{CLOSING})")),
    ("人名", re.compile(rf"(?<![{CJK}])(?P<v>[{SURNAMES}][{CJK}]{{1,2}})(?=\s*(?:{CLOSING}))")),
    ("人名", re.compile(rf"[{SURNAMES}](?:[○〇◯＊*]{{1,2}}[{CJK}]?|[OＯ]{{2}}|[OＯ][{CJK}])")),
]
SUSPECTS = [  # 只標示給人工看，不自動遮蔽
    ("可能是人名", re.compile(rf"[{SURNAMES}][{CJK}](?=\s?(?:{TITLES}))")),
    ("可能是校名簡稱", re.compile(rf"[{CJK}]{{1,2}}(?:科大|師大|教大|醫大)|(?<![平舞講電後])[台臺]大(?![學量部多致幅型小於概家樓力])|輔大")),
    ("可能是系所", re.compile(rf"[{CJK}]{{2,8}}(?<![關體聯派])(?:學系|系(?![統列數]))|[{CJK}]{{2,8}}研究所")),
    ("可能是學號或電話", re.compile(r"(?<![\d.])\d{7,10}(?![\d.])")),
    ("致謝", re.compile(r"致謝|誌謝|感謝")),
]
# 同一個字的常見異體；清單與報告寫法不同時仍要比對得到
VARIANTS = {c: g for g in ("台臺", "虛虚", "黃黄", "溫温", "涂凃", "峰峯", "群羣", "啟啓", "真眞", "恆恒", "衛衞", "吳吴呉", "陳陈", "張张", "劉刘", "楊杨", "趙赵",
                           "鄭郑", "許许", "謝谢", "鄧邓", "蔣蒋", "蕭萧肖", "羅罗", "葉叶", "蘇苏", "盧卢", "賴赖", "鍾鐘钟", "馬马", "馮冯", "孫孙", "顏颜", "龔龚", "嚴严",
                           "榮荣栄", "華华", "國国", "偉伟", "麗丽", "瑩莹", "靜静", "潔洁", "貞贞", "雲云", "鳳凤", "龍龙", "寶宝", "慶庆", "義义", "維维", "綺绮", "玲玲",
                           "惠恵", "德徳", "清淸", "青靑", "曉晓", "彥彦", "寧宁寗", "昇升", "姍姗", "珊珊", "強强", "勳勛勋", "穎頴颖", "鑫鑫", "裡裏", "琇琇", "淨净", "晴晴",
                           "敎教", "說説", "銳鋭", "悅悦", "稅税", "脫脱", "郞郎", "祿禄", "錄録", "綠緑", "內内", "戶户", "兪俞", "呂吕", "黑黒", "梁樑", "卻却", "於于", "潘潘")
            for c in g}
# 常見姓氏的英文拼法（威妥瑪、漢語拼音與慣用），用來找自引
ROMAN = {k: v.split() for k, v in (x.split(":") for x in (
    "陳:Chen Chern Tan|林:Lin Lim|黃:Huang Hwang|張:Chang Zhang Jang|李:Li Lee|王:Wang Wong|吳:Wu Woo|劉:Liu Liou Lyu|蔡:Tsai Tsay Cai|楊:Yang Young|許:Hsu Xu Sheu Shu|"
    "鄭:Cheng Zheng Jeng|謝:Hsieh Xie Shieh|郭:Kuo Guo|洪:Hung Hong Horng|曾:Tseng Zeng Tzeng|邱:Chiu Qiu Chiou|廖:Liao|賴:Lai|徐:Hsu Xu Shyu|周:Chou Zhou Jou|葉:Yeh Ye|蘇:Su Suh|"
    "莊:Chuang Zhuang Juang|呂:Lu Lyu Leu Lü|江:Chiang Jiang|何:Ho He|蕭:Hsiao Xiao Shiau Siao|羅:Lo Luo|高:Kao Gao|潘:Pan|簡:Chien Jian Chian|朱:Chu Zhu Ju|鍾:Chung Zhong Jong|鐘:Chung Zhong|"
    "彭:Peng|游:Yu You Yo|詹:Chan Zhan Jan|胡:Hu|施:Shih Shi Shy|沈:Shen|余:Yu|盧:Lu Lo|梁:Liang|趙:Chao Zhao Jaw|顏:Yen Yan|柯:Ko Ke Kuo|翁:Weng Wong|魏:Wei|孫:Sun|戴:Tai Dai|范:Fan|"
    "方:Fang|宋:Sung Song|鄧:Teng Deng|杜:Tu Du|傅:Fu|侯:Hou|曹:Tsao Cao|薛:Hsueh Xue|丁:Ting Ding|卓:Cho Zhuo Jwo|馬:Ma|董:Tung Dong|唐:Tang|藍:Lan|馮:Feng|姚:Yao|石:Shih Shi|蔣:Chiang Jiang|"
    "溫:Wen|紀:Chi Ji|連:Lien Lian|湯:Tang|康:Kang|田:Tien Tian|姜:Chiang Jiang|白:Pai Bai|涂:Tu|尤:Yu You Yo|巫:Wu|韓:Han|龔:Kung Gong|嚴:Yen Yan|袁:Yuan|黎:Li|金:Chin Jin King|童:Tung Tong|"
    "陸:Lu|夏:Hsia Xia|柳:Liu|邵:Shao|錢:Chien Qian|伍:Wu|倪:Ni|歐陽:Ouyang|歐:Ou|阮:Juan Ruan|古:Ku Gu|甄:Chen Zhen").split("|"))}
# 本校簡稱：只在報告屬於該校時自動遮蔽
ABBR = {"臺灣大學": ["臺大"], "清華大學": ["清大"], "陽明交通大學": ["陽明交大", "交大", "陽交大"], "交通大學": ["交大"], "成功大學": ["成大"],
        "政治大學": ["政大"], "臺灣師範大學": ["臺師大", "師大"], "彰化師範大學": ["彰師大"], "高雄師範大學": ["高師大"],
        "臺灣科技大學": ["臺科大"], "臺北科技大學": ["北科大"], "高雄科技大學": ["高科大"], "雲林科技大學": ["雲科大"],
        "屏東科技大學": ["屏科大"], "虎尾科技大學": ["虎科大"], "臺中科技大學": ["中科大"], "臺北教育大學": ["國北教大", "北教大"],
        "臺中教育大學": ["中教大"], "臺灣海洋大學": ["海大", "海洋大學"], "臺北大學": ["北大"], "輔仁大學": ["輔大"],
        "中國文化大學": ["文大", "文化大學"], "高雄醫學大學": ["高醫大", "高醫"], "臺北醫學大學": ["北醫大", "北醫"],
        "中國醫藥大學": ["中國醫大"], "臺北護理健康大學": ["北護"], "臺灣藝術大學": ["臺藝大"], "臺北藝術大學": ["北藝大"],
        "臺南藝術大學": ["南藝大"], "南臺科技大學": ["南臺科大"], "嘉義大學": ["嘉大"], "暨南國際大學": ["暨大"]}


# --------------------------------------------------------------------------- 文字
def match_form(t: str) -> str:
    """比對用的文字：逐字 NFKC、頁界換成換行（標題規則靠行首判斷），長度不變，所以位置可對回原文。"""
    return "".join(n if len(n := unicodedata.normalize("NFKC", c)) == 1 else c for c in t).replace(PB, "\n")


def send_form(t: str) -> str:
    """送出的文字：只把 CJK 相容字與部首轉成標準字，保留 R²、χ² 等上標。"""
    return "".join(unicodedata.normalize("NFKC", c) if "豈" <= c <= "﫿" or "⺀" <= c <= "⿟" else c for c in t)


def read_pdf(p: Path) -> list[dict]:
    """每頁的文字與圖片數。"""
    import pypdfium2 as pdfium
    import pypdfium2.raw as raw
    pdf = pdfium.PdfDocument(str(p))
    try:
        out = []
        for i in range(len(pdf)):
            pg = pdf[i]
            t = pg.get_textpage().get_text_bounded().replace("\r\n", "\n").replace("\r", "\n").replace(PB, "\n")
            # 控制字元與零寬字元會隔開姓名，先移除
            t = "".join(c for c in t if c == "\n" or c == "\t" or unicodedata.category(c) not in ("Cc", "Cf"))
            out.append({"text": t, "images": sum(1 for _ in pg.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE]))})
        return out
    finally:
        pdf.close()


# --------------------------------------------------------------------------- 遮蔽清單
def loose(term: str) -> str:
    """字間允許空白與換行；異體字互通。"""
    return r"\s*".join(f"[{VARIANTS[c]}]" if c in VARIANTS else re.escape(c) for c in re.sub(r"\s+", "", term))


def name_forms(raw: str) -> list[tuple[str, str]]:
    """清單或封面的姓名欄 → [(類別, 姓名)]。去掉職稱與括號；「甄 虛構」合成一個，超過四字才視為多人。"""
    out, raw = [], match_form(raw or "")
    out += [("英文姓名", m.strip(" ,.-")) for m in re.findall(r"[A-Za-z][A-Za-z\-]+(?:[ ,.]+[A-Za-z][A-Za-z\-]*)*", raw)
            if len(re.findall(r"[A-Za-z]+", m)) > 1]
    zh = re.sub(rf"(?:{TITLES}|{PERSON_TITLES}|所長|組長|專案|兼任|專任|特聘)+", " ", raw)
    zh = re.sub(rf"[^{CJK}\s、,;/]", " ", zh)
    for part in re.split(r"[、,;/]", zh):
        pieces = part.split()
        for n in ([x for x in ["".join(pieces)] if x] if len("".join(pieces)) <= 4 else pieces):
            if 2 <= len(n) <= 6:
                out.append(("人名", n))
    return out


def surname(name: str) -> str:
    return name[:2] if name[:2] in ROMAN else name[:1]


def latin_surname(term: str) -> str:
    """有逗號時姓在前，否則當作在後。"""
    w = re.findall(r"[A-Za-z]+", term)
    return w[0] if "," in term else w[-1]


def latin(term: str) -> str:
    """英文姓名：姓在前、姓在後，以及「姓, 名縮寫」（自引常用）。"""
    w = re.findall(r"[A-Za-z]+", term)
    forms = [w, w[1:] + w[:1], w[-1:] + w[:-1]]
    pats = [r"[\s,.\-]*".join(f) for f in forms]
    if len(w) > 1:
        sur = latin_surname(term)
        given = w[1:] if "," in term else w[:-1]
        pats.append(sur + r",?\s*" + r"[\s.\-]*".join(g[0].upper() for g in given) + r"\.?")
    return r"(?<![A-Za-z])(?:" + "|".join(pats) + r")(?![A-Za-z])"


def school_variants(name: str) -> set[str]:
    n = re.sub(r"\s+|[（(].*?[)）]", "", name or "").replace("台", "臺")
    n = n.split("財團法人")[-1]
    core = re.sub(r"^(?:國立|私立|(?:臺北)?市立)", "", n)
    stem = re.sub(r"(?:科技|技術)?(?:大學|學院)$|專科學校$", "", core)
    return {x for x in (n, core) if len(stem) >= 2 and len(x) >= 4}


def school_pattern(name: str) -> str:
    # 「臺灣大學生」多半指大學生，不是校名；「臺灣大學生物系」才是
    return loose(name) + (r"(?!\s*生(?![物命技醫態產化科]))" if name.endswith("大學") else "")


def dept_pattern(name: str) -> str:
    # 「資訊系統」「教育所需」不是系所
    tail = {"系": r"(?!\s*[統列數])", "所": r"(?!\s*[需有以謂提得能在用示述列呈屬學])"}.get(name[-1], "")
    return loose(name) + tail


def dept_variants(name: str) -> set[str]:
    out = set()
    for part in re.split(r"[/／、,，;；]", re.sub(r"\s+|[（(].*?[)）]", "", name or "")):
        core = re.sub(r"(?:學系|系|研究所|學位學程|學程|所)$", "", part)
        if len(core) < 2:
            continue
        out.add(part)
        if core != part:
            out |= {core + s for s in ("學系", "系", "研究所", "所", "學位學程")}
            if part.endswith(("系", "所")) and len(core) <= 8:  # 簡稱，例如企業管理 → 企管系
                out |= {core[0] + "".join(c) + s for k in (1, 2) for c in combinations(core[1:], k) for s in ("系", "所")}
    return {x for x in out if len(x) >= 3}


def cover_terms(cover: str) -> list[tuple[str, str]]:
    """封面的主持人、協同主持人與執行機構欄。值可能在標籤的下一行。"""
    out, lines = [], cover.split("\n")
    label = re.compile(r"(?:計畫|計劃|協同|共同)?主持人(?:姓名)?\s*(?:[（(][^)）]*[)）])?\s*[:：]?(.*)")
    for i, line in enumerate(lines):
        for m in label.finditer(line):
            v = m.group(1)
            if not v.strip(" \t:：_"):
                v = next((x for x in lines[i + 1: i + 3] if x.strip()), "")
                if COVER_FIELDS.search(v) or re.search(r"[:：]", v):
                    continue
            v = re.split(r"執行機構|執行期間|服務單位|(?:協同|共同)主持人", v)[0]
            out += [(k, n) for k, n in name_forms(v) if not re.search(r"大學|學院|學校|[系所無]|姓名|職稱|單位|年度|編號|計畫", n)]
    for v in re.findall(r"執行機構[^:：\n]*[:：]\s*([^\n]*(?:\n[^\n:：]{0,30}(?=\n|$))?)", cover):
        for part in re.split(r"[/／\s]+", v):
            s = re.match(rf"([{CJK}]+?(?:大學|學院|專科學校))(.*)", part)
            if s:
                out += [("學校", x) for x in school_variants(s.group(1))]
                part = s.group(2)
            if re.search(r"(?:系|所|學程|中心|學院|學科)$", part):
                out += [("系所", x) for x in dept_variants(part)]
    return out


def build_terms(rec: dict, cover: str, body: str, schools: set[str]) -> list[tuple[str, str, re.Pattern]]:
    """(類別, 字串, 規則)。長的先比對，避免只遮到一部分。"""
    raw = name_forms(rec.get("teacherName") or "")
    own = school_variants(rec.get("schoolName") or "")
    raw += [("系所", d) for d in dept_variants(rec.get("deptName") or "")]
    found = cover_terms(cover)
    raw += found
    own |= {v for k, v in found if k == "學校"}
    raw += [("學校", s) for s in own | schools]
    make = {"英文姓名": latin, "學校": school_pattern, "系所": dept_pattern}
    pats = {(k, t): make.get(k, loose)(t) for k, t in raw}
    for sur in sorted({surname(t) for k, t in raw if k == "人名"}):
        s = loose(sur)
        pats[("姓氏", sur + "＋職稱")] = rf"(?<![提最較很地雙對官])(?<![A-Za-z]){s}(?=\s?(?:{PERSON_TITLES}))"
        pats[("姓氏", sur + "＋年份")] = rf"(?<![{CJK}]){s}(?=\s*(?:等人?)?\s*[（(,，]\s*(?:19|20)\d{{2}})"
        if en := ROMAN.get(sur):
            alt = "|".join(f"{e}|{e.upper()}" for e in en)
            # 「Chen, H.-K.」「Chen (2018)」「Chen et al., 2018」「H. K. Chen」；同姓的他人也會遮到，不影響編碼
            pats[("姓氏", sur + "＋自引")] = (rf"(?<![A-Za-z])(?:{alt})(?:,\s*[A-Z]\s?\.(?:[\s\-]*[A-Z]\s?\.)*(?![A-Za-z])|"
                                         rf"(?=\s*(?:et\s+al\.?|(?:&|and)\s+[A-Z][A-Za-z\-]+)?\s*[,，]?\s*[（(]?\s*{YEAR}(?!\d)))|"
                                         rf"(?<![A-Za-z])[A-Z]\.(?:[\s\-]*[A-Z]\.)?\s*(?:{alt})(?![A-Za-z])")
    for full, abbrs in ABBR.items():
        if full in own:
            for a in abbrs:
                guard = len(a) == 2
                pats[("學校", a)] = (r"(?<![平舞講電後教形達完生變行社擴])" if guard else "") + loose(a) + \
                                   (r"(?![量部多致幅型小於概家樓力])" if guard else "")
    for s in own:  # 內文自訂的簡稱
        for m in re.finditer(school_pattern(s) + rf"\s*[（(]\s*(?:以下)?(?:簡稱|稱)\s*[:：為]?\s*[「『\"“]?([{CJK}A-Za-z]{{2,8}})", body):
            if m.group(1) not in ("本校", "該校", "學校"):
                pats[("學校", m.group(1))] = loose(m.group(1))
    return [(k, t, re.compile(p)) for (k, t), p in sorted(pats.items(), key=lambda x: (x[0][0] == "姓氏", -len(x[0][1]), x[0]))]


# --------------------------------------------------------------------------- 刪除範圍
class Text:
    """全文與行的對照。行以 (頁, 行) 表示，都從 1 起算。"""

    def __init__(self, pages: list[str]):
        self.raw = PB.join(pages)
        self.form = match_form(self.raw)
        self.lines, pos = [], 0
        for p, page in enumerate(pages, 1):
            for k, line in enumerate(page.split("\n"), 1):
                self.lines.append((p, k, pos, pos + len(line)))
                pos += len(line) + 1

    def between(self, a: int, b: int) -> set[tuple[int, int]]:
        return {(p, k) for p, k, s, e in self.lines if s < b and (e > a or s >= a)}


def cover_lines(t: Text) -> tuple[set, list[str], str]:
    """前三頁中封面欄位達兩項的頁。封面後同頁接內文時只刪到最後一個封面欄位。"""
    drop, flags, texts = set(), [], []
    for p in (1, 2, 3):
        rows = [(k, s, e) for q, k, s, e in t.lines if q == p]
        if not rows:
            break
        page = t.form[rows[0][1]: rows[-1][2]]
        # 封面欄位只看頁首 1500 字；第 2、3 頁須在行首且帶冒號，以免內文提到「執行期間」就被當成封面
        hits = [m for m in COVER_FIELDS.finditer(page, 0, 1500) if p == 1 or
                not page[page.rfind("\n", 0, m.start()) + 1: m.start()].strip() and re.match(r"[^\n]{0,60}[:：]", page[m.end():])]
        if len({h.group() for h in hits}) < 2:
            if p == 1:
                continue
            break
        cut = len(page)
        if body := BODY_HEAD.search(page, hits[-1].end()):
            cut = body.start()
            flags.append("封面與內文同頁")
        elif len(page) > 1500:
            nl = page.find("\n", hits[-1].end())
            cut = nl if nl > 0 else cut
            flags.append("封面頁文字過長")
        drop |= {(p, k) for k, s, e in rows if s < rows[0][1] + cut}
        texts.append(page[:cut])
        if cut < len(page):
            break
    if not drop:
        flags.append("找不到封面")
    return drop, flags, "\n".join(texts)


def reference_lines(t: Text, after: int) -> tuple[set, list[str], dict]:
    """參考文獻。從標題開始，逐行往下刪到書目特徵中斷、附件或下一個大標為止。
       標題後八行內沒有書目就不算（例如目錄最後一行的「參考文獻」），以免刪掉整份內文。
       沒有可用標題時，改找後半部連續的書目。含統計結果或刪除比例過高時不刪，加上提示。"""
    rows = [(p, k, s, e, t.form[s:e]) for p, k, s, e in t.lines if s >= after and t.form[s:e].strip()]
    total = sum(len(r[4]) for r in rows) or 1
    entry = [bool(ENTRY.search(r[4])) for r in rows]
    stop = [bool(APPENDIX.match(r[4]) or (m := END_HEAD.match(r[4])) and m.group("num")) and not entry[i] for i, r in enumerate(rows)]
    drop, flags, used, info = set(), [], 0, {"rule": "none", "start": "", "end": "", "entries_left": 0}

    def extent(i: int) -> int:
        """從第 i 行往下，回傳書目結束的下一行。"""
        last, j = i, i + 1
        while j < len(rows) and not stop[j] and not REFS_LINE.match(rows[j][4]):
            if entry[j]:
                last = j
            elif j - last > 5:  # 一筆書目折成數行；超過五行沒有特徵就視為結束
                break
            j += 1
        else:
            return j
        end = last + 1
        while end < min(last + 3, len(rows)) and not re.search(r"[.。]\s*$", rows[end - 1][4]):
            end += 1
        return end

    def take(i: int, j: int, rule: str) -> bool:
        nonlocal used
        if STAT_RE.search("\n".join(r[4] for r in rows[i:j])):
            flags.append("參考文獻段落含統計結果，未刪除")
            return False
        n = sum(len(r[4]) for r in rows[i:j])
        if (used + n) / total > MAX_REF_SHARE:
            flags.append("刪除比例過高，參考文獻未刪除")
            return False
        used += n
        drop.update((r[0], r[1]) for r in rows[i:j])
        info.update(rule=rule, start=info["start"] or round(100 * i / len(rows)), end=round(100 * j / len(rows)))
        return True
    late = False
    for i, r in enumerate(rows):
        if REFS_LINE.match(r[4]) and (r[0], r[1]) not in drop:
            if any(entry[i + 1: i + 9]) and not any(stop[i + 1: i + 1 + entry[i + 1: i + 9].index(True)]):
                take(i, extent(i), "heading")
            elif i > len(rows) / 2:
                late = True
    # 標題可能只是教案裡的「參考資料」，真正的書目沒有標題；後半部剩下的連續書目也要處理
    best, i = None, len(rows) // 2
    while i < len(rows):
        if not entry[i] or (rows[i][0], rows[i][1]) in drop:
            i += 1
            continue
        j = extent(i)
        if sum(entry[i:j]) >= 5 and (best is None or j - i > best[1] - best[0]):
            best = (i, j)
        i = max(j, i + 1)
    if best and not any("未刪除" in f for f in flags):
        rule = "heading+cluster" if drop else "cluster"
        if take(*best, rule):
            flags.append("沒有可用的參考文獻標題，依書目格式刪除" if rule == "cluster" else "標題以外另有連續書目，依書目格式刪除")
    left = sum(e for i, e in enumerate(entry) if i >= len(rows) / 2 and (rows[i][0], rows[i][1]) not in drop)
    info["entries_left"] = left
    if drop and left >= 5:
        flags.append("可能還有書目沒刪")
    if not drop:
        flags.append("沒有刪到參考文獻")
        if late:
            flags.append("參考文獻標題後不像書目，未刪除")
    return drop, flags, info


def parse_lines(v: str) -> tuple[int, int, int]:
    m = re.fullmatch(r"\s*(\d+)\s*[:：]\s*(\d+)(?:\s*-\s*(\d+))?\s*", v)
    if not m:
        sys.exit(f"overrides.csv 的行範圍格式錯誤：{v!r}，應為 頁碼:起行-迄行")
    return int(m[1]), int(m[2]), int(m[3] or m[2])


# --------------------------------------------------------------------------- 單份報告
def find_masks(text: str, terms, extra: list[str], keep: list[str]) -> list[tuple[int, int, str]]:
    """不重疊的遮蔽範圍。人工補遮優先，其次清單，再來是格式規則。"""
    spans: list[tuple[int, int, str]] = []
    keep_n = {re.sub(r"\s", "", match_form(k)) for k in keep}

    def add(a, b, label):
        if a < b and re.sub(r"\s", "", text[a:b]) not in keep_n and not any(a < y and x < b for x, y, _ in spans):
            spans.append((a, b, label))
    for e in extra:
        for m in re.finditer(loose(match_form(e)), text):
            add(*m.span(), "人工遮蔽")
    # 電子郵件與網址先於清單，否則只會遮到其中的一部分
    for label, pat in PII[:2]:
        for m in pat.finditer(text):
            add(*m.span(), label)
    for label, _, pat in terms:
        for m in pat.finditer(text):
            add(*m.span(), "人名" if label in ("英文姓名", "姓氏") else label)
    for label, pat in PII[2:]:
        for m in pat.finditer(text):
            g = "v" if "v" in pat.groupindex else pat.groups if label == "計畫編號" and pat.groups else 0
            if label == "人名" and set(m.group(g)[1:]) & NOT_NAME:
                continue
            add(*m.span(g), label)
    unit = re.compile(rf"\s*(?!的)((?:(?![的之是在與及和或為有])[{CJK}]){{2,12}}?(?:學系|系(?![統列數])|研究所|學程|中心|學院))")
    for a, b, label in list(spans):  # 緊接在校名後的單位
        if label == "學校" and (m := unit.match(text, b)):
            add(*m.span(1), "系所")
    return sorted(spans)


def apply_masks(raw: str, spans) -> str:
    out, pos = [], 0
    for a, b, label in spans:
        out += [raw[pos:a], f"[{label}]", "".join(c for c in raw[a:b] if c in "\n" + PB)]
        pos = b
    return "".join(out + [raw[pos:]])


def leaks(sent: str, terms, keep: list[str]) -> list[str]:
    """遮蔽後再查一次：去掉空白與間隔符號，看姓名是否還在。用的是同一份姓名，所以查不到清單本身的錯誤（見 cover_mismatch）。"""
    flat = re.sub(r"[\s.·‧・\-_|]+", "", match_form(sent))
    keep_n = {re.sub(r"\s", "", k) for k in keep}
    return sorted({t for label, t, _ in terms if label == "人名" and t not in keep_n and re.search(loose(t), flat)})


def near_names(names: set[str]) -> re.Pattern | None:
    """三字以上姓名只差一個字的寫法，用來發現清單沒有的異體字或無法解碼的字。"""
    alts = [a for n in names if len(n) >= 3 for a in (loose(n[0]) + r"\s?\S" + r"\s*" + loose(n[2:]), r"[^\s\[\]]" + r"\s*" + loose(n[1:]))]
    return re.compile("|".join(alts)) if alts else None


def deidentify(pages: list[dict], rec: dict, schools: set[str] = frozenset(), overrides: list[tuple[str, str]] = ()) -> dict:
    ov = {a: [v for x, v in overrides if x == a] for a in ("mask", "keep", "drop_page", "drop_lines", "restore_lines")}
    t = Text([p["text"] for p in pages])
    drop, flags, cover = cover_lines(t)
    first = min((s for p, k, s, e in t.lines if (p, k) not in drop), default=0)
    cover_n = len(drop)
    refs, ref_flags, ref_info = reference_lines(t, first)
    drop |= refs
    flags += ref_flags
    for v in ov["drop_page"]:
        drop |= {(p, k) for p, k, *_ in t.lines if p == int(v)}
    for act in ("restore_lines", "drop_lines"):
        for v in ov[act]:
            p, a, b = parse_lines(v)
            sel = {(p, k) for k in range(a, b + 1)}
            drop = drop - sel if act == "restore_lines" else drop | sel

    # 刪除的行留空，行號與頁界不變
    raw = list(t.raw)
    for p, k, s, e in t.lines:
        if (p, k) in drop:
            raw[s:e] = "\0" * (e - s)
    raw = "".join(raw)
    form = match_form(raw)
    pi = name_forms(rec.get("teacherName") or "")
    pi_zh = {n for k, n in pi if k == "人名"}
    if not pi:
        flags.append("清單沒有可用的主持人姓名")
    elif cover and not any(re.search(loose(n) if k == "人名" else latin(n), match_form(cover)) for k, n in pi):
        flags.append("封面姓名與清單不符")
    terms = build_terms(rec, cover, form, schools)
    spans = find_masks(form, terms, ov["mask"], ov["keep"])
    masked = apply_masks(raw, spans).replace("\0", "")
    if STAT_RE.findall(form) != STAT_RE.findall(match_form(apply_masks(raw, spans))):
        flags.append("遮蔽動到統計數值")
    kept = {p for p, k, s, e in t.lines if (p, k) not in drop and raw[s:e].strip()}
    blank = {i for i, p in enumerate(pages, 1) if not p["text"].strip()}
    image_pages = [i for i, p in enumerate(pages, 1) if p.get("images") and i in kept | blank]
    parts = []
    for n, body in enumerate(masked.split(PB), 1):
        body = re.sub(r"\n{3,}", "\n\n", send_form(body)).strip("\n")
        mark = "；有圖片，未附上" if n in image_pages else ""  # 讓模型知道可能有看不到的表格，不可直接判為未報告
        parts.append(f"[第 {n} 頁{mark}]\n{body}" if n in kept else f"[第 {n} 頁：{'沒有文字' if n in blank else '已刪除'}{mark}]")
    sent = "\n\n".join(parts) + "\n"
    leak = leaks(sent, terms, ov["keep"])
    if leak:
        flags.append("遮蔽後仍找到姓名")
    letters = [len(re.findall(f"[{CJK}A-Za-z]", x)) for x in (t.form, sent)]
    if letters[0] < 1500:
        flags.append("文字過少，可能是掃描檔或字型無法解碼")
    elif letters[1] < max(1500, 0.4 * letters[0]):
        flags.append("刪除過多")
    roman = {latin_surname(x) for k, x, _ in terms if k == "英文姓名"} | {e for k, x, _ in terms if k == "人名" for e in ROMAN.get(surname(x), [])}
    pats = [("可能是主持人的英文姓氏", re.compile(rf"(?<![A-Za-z])(?:{'|'.join(sorted(roman))})(?![A-Za-z])"))] if roman else []
    if near := near_names({x for k, x, _ in terms if k == "人名"}):
        pats.insert(0, ("疑似姓名的其他寫法", near))
    pats += SUSPECTS
    suspects = [(a.start(), a.end(), label) for label, pat in pats for a in pat.finditer(form)
                if not any(a.start() < y and x < a.end() for x, y, _ in spans)]
    n_near = sum(x == "疑似姓名的其他寫法" for *_, x in suspects)
    if n_near:
        flags.append("有疑似姓名的其他寫法")
    app = next((s for p, k, s, e in t.lines if s > len(t.form) / 3 and APPENDIX.match(t.form[s:e])), None)
    hits = [m.start() for n in pi_zh for m in re.finditer(loose(n), form)]
    diag = {"pages": len(pages), "raw_letters": letters[0], "kept_letters": letters[1], "cover_lines": cover_n,
            "cover_name_ok": int("封面姓名與清單不符" not in flags and bool(cover)), "ref_rule": ref_info["rule"],
            "ref_start_pct": ref_info["start"], "ref_end_pct": ref_info["end"], "ref_lines": len(refs), "ref_entries_left": ref_info["entries_left"], "appendix_found": int(app is not None),
            "pi_name_body": sum(app is None or h < app for h in hits), "pi_name_appendix": sum(app is not None and h >= app for h in hits),
            "near_names": n_near}
    return {"text": sent, "diag": diag, "flags": list(dict.fromkeys(flags)), "leaks": leak, "image_pages": image_pages, "spans": spans,
            "suspects": sorted(suspects), "drop": drop, "view": t, "raw": raw,
            "counts": Counter(label for *_, label in spans), "dropped_lines": len(drop)}


# --------------------------------------------------------------------------- 檢查頁面
CSS = """body{font:15px/1.7 sans-serif;margin:1.5rem auto;max-width:62rem;padding:0 1rem;color:#222}
.l{display:flex;gap:.8rem}.n{color:#999;width:3.2rem;text-align:right;flex:none;user-select:none}.t{white-space:pre-wrap;overflow-wrap:anywhere}
.x .t{color:#aaa;text-decoration:line-through}mark{background:#ffd54f;padding:0 .15em}mark.s{background:#b3e5fc}
h2{font-size:1rem;border-top:1px solid #ccc;padding-top:.8rem}.warn{color:#b00020}table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:.2rem .5rem;text-align:left}"""


def page(title: str, body: str) -> str:
    return (f'<!DOCTYPE html><html lang="zh-Hant"><head><meta charset="utf-8"><title>{html.escape(title)}</title>'
            f"<style>{CSS}</style></head><body>{body}</body></html>")


def review_html(code: str, no: str, r: dict) -> str:
    esc, t = html.escape, r["view"]
    marks = [(a, b, "", f"遮蔽：{x}") for a, b, x in r["spans"]]
    for a, b, x in r["suspects"]:
        if not any(a < q and p < b for p, q, *_ in marks):
            marks.append((a, b, "s", x))
    marks.sort()
    out = [f"<h1>{esc(code)}（編號 {esc(no)}）</h1><p>黃底會被遮蔽（游標停留可看類別），藍底是程式不確定、會照原樣送出的字，刪除線是已刪除的內容。"
           "行號可用於 overrides.csv 的 drop_lines 與 restore_lines。</p>"]
    if not r["flags"]:
        out.append("<p>程式沒有提示，但仍可能有漏遮，請照樣看完全文，特別是附錄的問卷與同意書。</p>")
    if r["flags"]:
        out.append('<p class="warn">請特別檢查：' + esc("；".join(r["flags"])) + (f"（{esc('、'.join(r['leaks']))}）" if r["leaks"] else "") + "</p>")
    if r["image_pages"]:
        out.append(f"<p>含圖片的頁：{'、'.join(map(str, r['image_pages']))}。圖片不會送出；若表格只有圖片，請在 note 註明。</p>")
    last, j = 0, 0
    for p, k, s, e in t.lines:
        if p != last:
            out.append(f"<h2>第 {p} 頁</h2>")
            last = p
        while j < len(marks) and marks[j][1] <= s:
            j += 1
        frag, pos, i = [], s, j
        if (p, k) not in r["drop"]:
            while i < len(marks) and marks[i][0] < e:
                a, b, cls, tip = marks[i]
                a, b = max(a, s), min(b, e)
                frag += [esc(t.raw[pos:a]), f'<mark class="{cls}" title="{esc(tip)}">{esc(t.raw[a:b])}</mark>']
                pos, i = b, i + 1
        frag.append(esc(t.raw[pos:e]))
        out.append(f'<div class="l{" x" if (p, k) in r["drop"] else ""}"><span class="n">{k}</span><span class="t">{"".join(frag)}</span></div>')
    return page(code, "\n".join(out))


# --------------------------------------------------------------------------- 指令
def read_csv(p: Path) -> list[dict]:
    return list(csv.DictReader(p.open(newline="", encoding="utf-8-sig"))) if p.exists() else []


def save_csv(p: Path, rows: list[dict], fields: list[str]) -> None:
    tmp = p.with_suffix(".tmp")
    with tmp.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    tmp.replace(p)


def sha(t: str) -> str:
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def check_out_dir(d: Path) -> None:
    """輸出含姓名與報告全文，不可落在 git 會追蹤的位置。"""
    d = d.resolve()
    near = next(p for p in (d, *d.parents) if p.is_dir())  # 也檢查別的 clone 或 worktree
    inside = subprocess.run(["git", "rev-parse", "--is-inside-work-tree"], cwd=near, capture_output=True).returncode == 0
    if inside and subprocess.run(["git", "check-ignore", "-q", str(d / "x")], cwd=near).returncode != 0:
        sys.exit(f"{d} 在 git 資料夾內，但沒有被 .gitignore 排除。請改用 data/deid_* 或 repo 之外的資料夾。")


REVIEW = ["code", "no", "pi_leak_1_0", "decision", "checked_by", "note", "flags", "leaks", "image_pages", "masked", "suspects", "dropped_lines", "pages",
          "chars", "text_sha256", "rule_version"]


DIAG = ["no", "pages", "raw_letters", "kept_letters", "cover_lines", "cover_name_ok", "ref_rule", "ref_start_pct", "ref_end_pct", "ref_lines", "ref_entries_left",
        "appendix_found", "pi_name_body", "pi_name_appendix", "near_names", "flags"]


def human_fields(prev: dict) -> dict:
    """人工欄位重跑後保留。舊版把「外洩=1／0」記在 note 開頭，搬到 pi_leak_1_0。"""
    leak, note = (prev.get("pi_leak_1_0") or "").strip(), prev.get("note") or ""
    if not leak and (m := re.match(r"\s*外洩\s*[=＝:：]\s*([01])[\s；;，,。]*", note)):
        leak, note = m.group(1), note[m.end():]
    return {"pi_leak_1_0": leak, "note": note}


def cmd_run(a) -> None:
    check_out_dir(a.out_dir)
    local = a.out_dir / "local"
    for d in ("text", "review"):
        (local / d).mkdir(parents=True, exist_ok=True)
    key = read_csv(a.key)
    if not key or not {"no", "id"} <= set(key[0]):
        sys.exit(f"{a.key} 需要 no 與 id 欄。")
    if a.only:
        want = {int(x) for x in a.only.split(",")}
        key = [k for k in key if int(k["no"]) in want]
        if gone := want - {int(k["no"]) for k in key}:
            sys.exit(f"{a.key} 沒有編號 {sorted(gone)}。")
    recs = {r["id"]: r for r in (json.loads(l) for l in a.records.read_text(encoding="utf-8").split("\n") if l.strip())}
    if lost := [k["no"] for k in key if k["id"] not in recs]:
        sys.exit(f"records 找不到這些編號的報告：{lost}")
    schools = set().union(*(school_variants(r.get("schoolName") or "") for r in recs.values()))
    codes = {r["id"]: r["code"] for r in read_csv(local / "map.csv")}
    ov_path = local / "overrides.csv"
    if not ov_path.exists():
        save_csv(ov_path, [], ["code", "action", "value"])
    ov = [r for r in read_csv(ov_path) if r["code"]]
    if bad := [r for r in ov if r["action"] not in ("mask", "keep", "drop_page", "drop_lines", "restore_lines") or not (r["value"] or "").strip()]:
        sys.exit(f"overrides.csv 有無法辨識的列：{bad}")
    old = {r["code"]: r for r in read_csv(local / "review.csv")}
    new, maps = {}, {r["code"]: r for r in read_csv(local / "map.csv")}
    failed, diags = [], {r["no"]: r for r in read_csv(a.out_dir / "diag.csv")}
    for k in key:
        used = set(codes.values())
        while (code := codes.get(k["id"])) is None:
            if (c := "R" + secrets.token_hex(3).upper()) not in used:  # 隨機代碼，不含編號或年度
                codes[k["id"]] = c
        pdf = a.pdf_dir / f"{int(k['no']):03d}.pdf"
        maps[code] = {"code": code, "no": k["no"], "id": k["id"]}
        prev = old.get(code, {})
        try:
            r = deidentify(read_pdf(pdf), recs[k["id"]], schools, [(o["action"], o["value"].strip()) for o in ov if o["code"] == code])
        except Exception as e:  # 單份失敗不影響其他份；舊檔移除，避免誤用
            (local / "text" / f"{code}.txt").unlink(missing_ok=True)
            (local / "review" / f"{code}.html").unlink(missing_ok=True)
            failed.append(k["no"])
            new[code] = {"code": code, "no": k["no"], "flags": f"處理失敗：{type(e).__name__}", **human_fields(prev)}
            diags[k["no"]] = {"no": k["no"], "flags": new[code]["flags"]}
            continue
        (local / "text" / f"{code}.txt").write_text(r["text"], encoding="utf-8", newline="\n")
        (local / "review" / f"{code}.html").write_text(review_html(code, k["no"], r), encoding="utf-8")
        same = prev.get("text_sha256") == sha(r["text"])
        new[code] = {"code": code, "no": k["no"], "decision": prev.get("decision", "") if same else "",
                     "checked_by": prev.get("checked_by", "") if same else "", **human_fields(prev),
                     "flags": "；".join(r["flags"]), "leaks": "、".join(r["leaks"]), "image_pages": " ".join(map(str, r["image_pages"])),
                     "masked": "；".join(f"{x} {n}" for x, n in r["counts"].most_common()), "suspects": len(r["suspects"]),
                     "dropped_lines": r["dropped_lines"], "pages": len(r["text"].split("[第 ")) - 1, "chars": len(r["text"]),
                     "text_sha256": sha(r["text"]), "rule_version": VERSION}
        diags[k["no"]] = {"no": k["no"], **r["diag"], "flags": new[code]["flags"]}
    save_csv(local / "map.csv", list(maps.values()), ["code", "no", "id"])
    rows = sorted({**old, **new}.values(), key=lambda r: int(r["no"]))
    save_csv(local / "review.csv", rows, REVIEW)
    save_csv(a.out_dir / "diag.csv", sorted(diags.values(), key=lambda r: int(r["no"])), DIAG)
    cells = "".join(f'<tr><td>{r["no"]}</td><td><a href="{r["code"]}.html">{r["code"]}</a></td><td class="warn">{html.escape(r.get("flags") or "")}</td>'
                    f'<td>{html.escape(r.get("masked") or "")}</td><td>{r.get("suspects", "")}</td><td>{html.escape(r.get("decision") or "")}</td></tr>' for r in rows)
    (local / "review" / "index.html").write_text(page("去識別檢查", "<h1>去識別檢查</h1><p>每一份都要看過，沒有提示的也可能有漏遮。看完在 review.csv 填 pi_leak_1_0（1＝有外洩、0＝沒有）、decision 與 checked_by。</p>"
        f"<table><tr><th>編號</th><th>代碼</th><th>請特別檢查</th><th>已遮蔽</th><th>待確認字詞</th><th>檢查結果</th></tr>{cells}</table>"), encoding="utf-8")
    print(f"處理 {len(key)} 份，失敗 {len(failed)} 份{failed or ''}；需特別檢查 {sum(bool(r.get('flags')) for r in new.values())} 份；"
          f"已有檢查結果 {sum(bool(r.get('decision')) for r in new.values())} 份。")
    for f, n in Counter(f for r in new.values() for f in (r.get("flags") or "").split("；") if f).most_common():
        print(f"  {f}：{n}")


def cmd_release(a) -> None:
    check_out_dir(a.out_dir)
    local, out = a.out_dir / "local", a.out_dir / "release"
    rows, ok, no = read_csv(local / "review.csv"), [], Counter()
    for r in rows:
        f = local / "text" / f"{r['code']}.txt"
        if (r["decision"] or "").strip() != "通過" or not (r["checked_by"] or "").strip():
            no["尚未通過人工檢查"] += 1
        elif (r.get("pi_leak_1_0") or "").strip() != "0":
            no["pi_leak_1_0 不是 0"] += 1
        elif r["leaks"]:
            no["仍找到姓名"] += 1
        elif not f.exists() or hashlib.sha256(f.read_bytes()).hexdigest() != r["text_sha256"]:
            no["檢查後內容有變"] += 1
        else:
            ok.append((r, f))
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("R*.txt"):  # 撤回不再通過的檔案
        f.unlink()
    for r, f in ok:
        (out / f.name).write_bytes(f.read_bytes())
    save_csv(out / "manifest.csv", [{"code": r["code"], "text_sha256": r["text_sha256"], "chars": r["chars"], "pages": r["pages"],
                                     "rule_version": r["rule_version"], "released": date.today().isoformat()} for r, _ in ok],
             ["code", "text_sha256", "chars", "pages", "rule_version", "released"])
    print(f"可送出 {len(ok)} 份；未放行 {sum(no.values())} 份 {dict(no) or ''}")


def main() -> None:
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--pdf-dir", type=Path, required=True)
    r.add_argument("--key", type=Path, required=True, help="含 no、id 欄的對照表；PDF 檔名為三位數編號")
    r.add_argument("--records", type=Path, default=DATA / "records.jsonl")
    r.add_argument("--only", help="只處理這些編號，以逗號分隔")
    r.add_argument("--out-dir", type=Path, required=True)
    r.set_defaults(fn=cmd_run)
    q = sub.add_parser("release")
    q.add_argument("--out-dir", type=Path, required=True)
    q.set_defaults(fn=cmd_release)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
