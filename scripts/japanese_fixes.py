"""Offline corrections for verified extraction errors and context-dependent readings."""
if __name__ == "__main__":
    if __package__:
        from .budget import guard
    else:
        from budget import guard
    guard()


import json
import re
from pathlib import Path

CORRECTIONS = json.loads(
    (Path(__file__).resolve().parents[1] / "data/japanese_fixes.json").read_text()
)
NUMBER = "一二三四五六七八九十百千万億〇零"
NUMERALS = NUMBER + "0123456789０１２３４５６７８９"
DIGITS = str.maketrans(
    "123456789１２３４５６７８９", "一二三四五六七八九一二三四五六七八九"
)
KIN = {"父": "とう", "母": "かあ", "姉": "ねえ", "兄": "にい"}
COUNTERS = {
    "本": ("ほん", "ぽん", "ぼん"),
    "匹": ("ひき", "ぴき", "びき"),
    "杯": ("はい", "ぱい", "ばい"),
}
DATES = {
    "二": "ふつ",
    "三": "みっ",
    "四": "よっ",
    "五": "いつ",
    "六": "むい",
    "七": "なの",
    "八": "よう",
    "九": "ここの",
}
TIMES = {"四": "よ", "七": "しち", "九": "く"}
MONTHS = {"四": "し", "七": "しち", "九": "く"}
DAY_NUMBER = re.compile(r"([0-9０-９]+)$")
SMALL = {"一": "いっ", "六": "ろっ", "八": "はっ", "十": "じゅっ", "百": "ひゃっ"}


def clean_source(text, url=""):
    text = text.replace("｢", "「").replace("｣", "」")
    if text.startswith(
        ("むかしむかし、\n猟師\nに\n追", "むかしむかし、\n雲の上\nの\n天上")
    ):
        text = text.replace("\n", "")
    if url.startswith("https://8iku.com/"):
        text = re.sub(r"(?<![。！？!?」』）｣…])\n(?![「『（])", "", text)
    text = text.replace("タ方", "夕方").replace("タ食", "夕食").replace("⻑", "長")
    text = re.sub(r"\((かいもんだけ|かなず|おおすぎだに)→[^)]+\)", r"(\1)", text)
    text = text.replace(
        "(ひねずみのかわごろも→火ネズミと呼ばれる伝説のネズミの皮で作った燃えない布》",
        "》",
    )
    text = text.replace("→『切れない紙』", "")
    text = text.replace("小憎さん", "小僧さん").replace("小憎、それでは", "小僧、それでは")
    if url.endswith("/minwa2/05/27.html"):
        repeat = text.find("むかしむかし", 1)
        if repeat > 0 and text[:repeat].strip() == text[repeat:].strip():
            text = text[:repeat].strip()
    if url.endswith("/minwa/03/16.htm"):
        text = text.replace("一尺は約百八十センチ", "六尺は約百八十センチ")
    for before, after in CORRECTIONS.get(url, []):
        text = text.replace(before, after)
    return text


def contextual_reading(term, ruby, left, right):
    prev = left[-1:].translate(DIGITS)
    nxt = right[:1]
    if term in KIN and right.startswith(("さん", "ちゃん", "さま", "様")):
        return KIN[term]
    if term == "何" and right.startswith(
        (
            "を",
            "も",
            "か",
            "が",
            "や",
            "に",
            "し",
            "より",
            "ひとつ",
            "一つ",
            "不自由",
            "気な",
        )
    ):
        return "なに"
    if term == "仏" and right.startswith(
        ("さま", "様", "の", "に", "は", "も", "が", "な", "を", "だ", "と")
    ):
        return "ほとけ"
    if (
        term == "都"
        and ruby == "と"
        and not left.endswith(("東京", "京都"))
        and right.startswith(("の", "に", "へ", "から", "を", "で", "まで", "も"))
    ):
        return "みやこ"
    if (
        term == "表"
        and ruby == "ひょう"
        and right.startswith(("の", "へ", "から", "で", "に", "を", "が", "参道"))
    ):
        return "おもて"
    if term == "言" and ruby == "ゆ" and nxt == "う":
        return "い"
    if term == "日" and left.endswith("曜"):
        return "び"
    if term == "海" and left.endswith("一日中"):
        return "うみ"
    if term == "日中" and prev == "一":
        return "にちじゅう"
    if term == "中" and left.endswith("一日"):
        return "じゅう"
    if (
        term == "中"
        and ruby == "ちゅう"
        and left.endswith(
            (
                "世界",
                "日本",
                "国",
                "村",
                "町",
                "一晩",
                "一年",
                "体",
                "屋敷",
                "家",
                "部屋",
                "そこら",
                "ここら",
                "今日",
            )
        )
    ):
        return "じゅう"
    if term == "方" and left.endswith(("あなた", "お前", "先生", "皆さま", "皆様")):
        return "がた"
    if term in ("一日", "１日", "1日"):
        return "ついたち" if left.endswith("月") else "いちにち"
    if (
        term == "日"
        and not right.startswith("曜")
        and (number := DAY_NUMBER.search(left))
    ):
        return "か" if int(number[1]) in (*range(2, 11), 14, 20, 24) else "にち"
    if term == "一" and nxt == "晩":
        return "ひと"
    if term == "一" and right.startswith(
        (
            "軒",
            "件",
            "個",
            "回",
            "歩",
            "発",
            "頭",
            "冊",
            "杯",
            "本",
            "匹",
            "歳",
            "才",
            "週間",
            "分間",
            "生懸命",
            "か月",
            "ヶ月",
            "キロ",
        )
    ):
        return "いっ"
    if term in SMALL and nxt in COUNTERS:
        return SMALL[term]
    if term in COUNTERS and prev and prev in NUMBER + "何":
        plain, p, b = COUNTERS[term]
        if prev in SMALL:
            return p
        if prev in "三千何万":
            return b
        if prev in "二四五七九":
            return plain
    if term == "文" and prev and prev in NUMBER:
        return "もん"
    if term == "分間" and prev and prev in "一三四六八十０0":
        return "ぷんかん"
    if term == "分" and prev and prev in NUMBER + "０0":
        if left.endswith(
            ("両二", "両と五", "一本一", "本まげて五", "指が五", "半分の五", "三匁二")
        ) or right.startswith(
            (
                "銀",
                "金のお金",
                "くださる",
                "もくださる",
                "次郎",
                "しかないから、五分",
                "か三分、まけ",
                "、まけて",
            )
        ):
            return "ぶ"
        if left.endswith("五分五") or right.startswith("五分でした"):
            return "ぶ"
        if left.endswith("十") and right.startswith("に温"):
            return "ぶん"
        if ruby == "ふん" or (left[-1].isdigit() and not right.startswith("の")):
            return "ぷん" if prev in "一三四六八十０0" else "ふん"
    if nxt == "分":
        if term.endswith("十") and (
            len(term) > 1 or right.startswith(("分間", "分後", "分前", "分もかか"))
        ):
            return ruby.removesuffix("う") + "っ" if ruby.endswith("じゅう") else ruby
        if term in SMALL and right.startswith(("分間", "分後", "分前")):
            return SMALL[term]
    if term in TIMES and nxt == "時":
        return TIMES[term]
    if term in MONTHS and nxt == "月" and not left.endswith(("十", "百")):
        return MONTHS[term]
    if term == "四" and nxt == "人":
        return "よ"
    if nxt == "つ" and (term, ruby) in (
        ("四", "よん"),
        ("八", "よう"),
        ("六", "むい"),
        ("九", "きゅう"),
    ):
        return {"四": "よっ", "八": "やっ", "六": "むっ", "九": "ここの"}[term]
    if (
        nxt == "日"
        and term in DATES
        and (not prev or prev not in NUMERALS or term == "四" and prev == "十")
        and not left.endswith(("二、", "二三"))
    ):
        return DATES[term]
    if (
        term == "日"
        and prev in DATES
        and (len(left) < 2 or left[-2] not in NUMERALS or left.endswith("十四"))
        and not right.startswith("曜")
        and not left.endswith("二、三")
    ):
        return "か"
    if term == "一" and nxt == "日" and prev and prev in NUMBER:
        return "いち"
    if (
        term == "人"
        and prev in ("一", "二")
        and left.endswith(("一", "二"))
        and (len(left) < 2 or left[-2] not in NUMBER)
    ):
        return "り"
    if term in ("一", "二") and nxt == "人" and (not prev or prev not in NUMBER):
        return "ひと" if term == "一" else "ふた"
    return ruby


def fix_readings(parts, words):
    if not any(part[1] for part in parts):
        return parts
    text = "".join(p[0] for p in parts).replace(" ", "")
    pos = 0
    for index, part in enumerate(parts):
        surface, ruby, wi, _ = part
        if (
            surface == "日"
            and pos
            and text[pos - 1] in "1１"
            and (pos == 1 or text[pos - 2] not in NUMERALS)
        ):
            previous = parts[index - 1]
            if previous[0].endswith(text[pos - 1]) and not previous[1]:
                pos -= 1
                surface = part[0] = text[pos] + "日"
                previous[0] = previous[0][:-1]
        end = pos + len(surface.replace(" ", ""))
        if ruby:
            new = contextual_reading(
                surface, ruby, text[max(0, pos - 12) : pos], text[end : end + 12]
            )
            if new != ruby:
                part[1] = new
                if wi >= 0:
                    part[2] = -1
        pos = end
    return [part for part in parts if part[0]]
