if __name__ == "__main__":
    if __package__:
        from .budget import guard
    else:
        from budget import guard
    guard()

import hashlib
import json
import re
import statistics
from collections import Counter
from functools import lru_cache
from pathlib import Path

import fugashi
import jaconv
import pykakasi

if __package__:
    from .japanese_fixes import clean_source, fix_readings
    from .zh import coverage, load_archive, matching
else:
    from japanese_fixes import clean_source, fix_readings
    from zh import coverage, load_archive, matching

DATA = Path(__file__).resolve().parents[1] / "data"
TAGGER = fugashi.Tagger()
INLINE = re.compile(r"([一-龯々]+)[（(]([ぁ-んー]{1,18})[）)]")


@lru_cache
def reader():
    return pykakasi.kakasi()


@lru_cache(maxsize=4096)
def unknown_reading(text):
    return "".join(item["hira"] for item in reader().convert(text))


KANJI = re.compile(r"[一-龯々〇]")
WORDS = json.loads((DATA / "words.json").read_text())
SPECIAL = {}
for line in (DATA / "supplement.tsv").read_text().splitlines():
    word, reading, level, definition = line.split("\t")
    WORDS[word + "|" + reading] = [int(level), definition]
    SPECIAL[reading] = word

WORDS.update(json.loads((DATA / "note_corrections.json").read_text()))

COMPOUNDS = {
    "こじき": "こじき",
    "げたばこ": "げたばこ",
    "まねきねこ": "まねきねこ",
    "お店": "おみせ",
    "お茶": "おちゃ",
    "ふりだし": "ふりだす",
    "お寺": "おてら",
    "おてら": "おてら",
    "おしょうさん": "おしょうさん",
    "おでかけ": "おでかけ",
    "ぴかっと": "ぴかっと",
    "和尚さん": "おしょうさん",
    "おとのさま": "おとのさま",
    "おじいさん": "おじいさん",
    "おばあさん": "おばあさん",
    "一ぴき": "いっぴき",
    "一匹": "いっぴき",
    "おはなし": "おはなし",
    "むかしむかし": "むかしむかし",
}
COMPOUND = re.compile("|".join(COMPOUNDS))
RULES = []
for line in (DATA / "grammar.tsv").read_text().splitlines():
    level, term, zh, regex = line.split("\t")
    RULES.append((re.compile(regex), (term, "", int(level), zh)))
LEVELS = [f"N{n}{half}" for n in range(5, 0, -1) for half in "前後"]
PRIORITY = [
    "まねきねこ",
    "おおきなかぶ",
    "うさぎとかめ",
    "よくばりなイヌ",
    "桃太郎",
    "おむすびころりん",
    "一寸法師",
    "がんばっているみなさんへ",
    "かぼちゃん日本の秋へ",
    "三まいのおふだ",
    "怠け者のフウアン",
]


def sentences(text):
    text = re.sub(r"(?<=んだ) (?=でも |あさ|それ|「|おたんじょうび)", "\n", text)
    text = re.sub(r"(?<=、)\s*\n\s*", "", text)
    text = re.sub(r"(?<=[」』])\n(?=と(?:、|言|い|聞|思|答|叫))", "", text)
    result = []
    prefix = ""
    for paragraph in text.splitlines():
        for match in re.finditer(
            r"[^。！？!?]*?(?:[。！？!?]+[」』）”]*|[」』](?=\s*[「『]|\s+[^とっ、。]|$)|$)",
            paragraph.strip(),
        ):
            s = match.group().strip()
            if re.search("[ぁ-んァ-ヶ一-龯]", s):
                if s == "と。" and result and not prefix:
                    result[-1] += s
                else:
                    result.append(prefix + s)
                    prefix = ""
            elif s.count("「") > s.count("」"):
                prefix += s
            elif result and (s.count("」") > s.count("「") or s in ("》", "〉", "】")):
                result[-1] += prefix + s
                prefix = ""
    if prefix and result:
        result[-1] += prefix
    return result


@lru_cache(maxsize=50000)
def lookup(surface, base, lemma, kana, pos):
    if pos not in ("動詞", "形容詞", "名詞", "連体詞", "副詞", "形状詞", "接続詞"):
        return
    if base in (
        "ある",
        "いる",
        "する",
        "なる",
        "くれる",
        "れる",
        "られる",
        "これ",
        "それ",
        "もの",
        "こと",
        "ため",
        "よう",
        "ほう",
        "そう",
        "どう",
        "そんな",
        "ところ",
        "あれ",
        "この",
        "その",
        "どの",
        "あの",
    ):
        return
    candidates = [base, lemma]
    if not KANJI.search(base) and kana in SPECIAL:
        if kana in (
            "まち",
            "えど",
            "ねこ",
            "はずれ",
            "やさしい",
            "かぶ",
            "うさぎ",
            "かめ",
        ):
            candidates.insert(0, SPECIAL[kana])
        else:
            candidates.append(SPECIAL[kana])
    for word in candidates:
        key = word + "|" + kana
        if key in WORDS:
            return (word, kana, *WORDS[key])


def morph(text):
    offset = 0
    for t in TAGGER(text):
        s = t.surface
        f = t.feature
        reading = jaconv.kata2hira(f.kana or "")
        kana = jaconv.kata2hira(f.kanaBase or "")
        start = text.index(s, offset)
        offset = start + len(s)
        if s == "わけて" and text.startswith(("あげ", "くれ", "もら"), offset):
            yield (
                start,
                offset - 1,
                "わけ",
                ("分ける", "わける", *WORDS["分ける|わける"]),
                "動詞",
            )
            yield offset - 1, offset, "て", None, "助詞"
            continue
        word = lookup(s, f.orthBase or s, (f.lemma or s).split("-")[0], kana, f.pos1)
        if f.pos1 == "動詞" and not KANJI.search(s):
            left = text[max(0, start - 12) : start]
            if kana == "ならす" and re.search(
                r"(?:喉|のど)を(?:ごろごろ|ゴロゴロ)?$", left
            ):
                word = ("鳴らす", kana, *WORDS["鳴らす|ならす"])
            elif kana == "なる" and left.endswith(
                ("かみなりが", "雷が", "ベルが", "鐘が")
            ):
                word = ("鳴る", kana, *WORDS["鳴る|なる"])
            elif s == "おり" and left.endswith(("馬を", "うまを", "電車を", "バスを")):
                word = ("降りる", "おりる", *WORDS["降りる|おりる"])
        yield start, offset, reading, word, f.pos1


def annotate(sentence, words, grammar, readings):
    stripped = re.sub(r"\s+", "", sentence)
    tokens = list(morph(stripped))
    bounds = {a for a, *_ in tokens} | {len(stripped)}
    endings = {b: pos for a, b, _, _, pos in tokens}
    starts = {a: (kana, pos) for a, _, kana, _, pos in tokens}
    markers = {}
    for rule, entry in RULES:
        for m in rule.finditer(stripped):
            a, b = m.span()
            if entry[0] == "～よう（意向形）":
                if endings.get(b) != "動詞" or a in bounds:
                    continue
            elif entry[0] == "～くて" or entry[0] == "～くなる":
                if endings.get(a + 1) != "形容詞":
                    continue
            elif entry[0] == "～たら":
                if endings.get(b) != "助動詞":
                    continue
            elif a not in bounds or b not in bounds:
                continue
            if (
                entry[0] in ("～から", "～まで", "～より", "～だけ", "～のに")
                and endings.get(b) != "助詞"
            ):
                continue
            if (
                entry[0] in ("～て／で（句末）", "動詞て形（連接）")
                and endings.get(a) != "動詞"
            ):
                continue
            if entry[0] == "～ても" and (
                endings.get(a + 1) != "助詞"
                or endings.get(a) not in ("動詞", "形容詞", "助動詞")
            ):
                continue
            if entry[0] == "～ので" and (
                endings.get(b) not in ("助詞", "助動詞")
                or stripped[b:].startswith(("す", "した", "しょう"))
            ):
                continue
            if entry[0] in ("～とき", "～ときに") and starts[a][0] != "とき":
                continue
            if entry[0] == "～そうだ" and starts[a][1] == "副詞":
                continue
            if b - a > markers.get(a, (a, None))[0] - a:
                markers[a] = (b, entry)
    grammar_at = {}
    stop = 0
    for a, (b, item) in sorted(markers.items()):
        if a < stop:
            continue
        stop = b
        gi = grammar.setdefault(item, len(grammar))
        grammar_at.update(dict.fromkeys(range(a, b), gi))
    word_at = {}
    for match in COMPOUND.finditer(stripped):
        a, b = match.span()
        if a in bounds and b in bounds:
            k = COMPOUNDS[match.group()]
            word_at[a] = (b, (SPECIAL[k], k, *WORDS[SPECIAL[k] + "|" + k]))
    phrases = {}
    for term, kana in readings.items():
        if len(term) < 2 or term not in stripped:
            continue
        for match in re.finditer(re.escape(term), stripped):
            a, b = match.span()
            if a in bounds and b in bounds:
                phrases[a] = (b, kana)
    pieces = []
    skip = 0
    spaces = {
        m.start() - i: m.group()
        for i, m in enumerate(re.finditer(" ", re.sub(r"\s+", " ", sentence)))
    }

    def append(start, end, ruby, wi, gi):
        if start >= end:
            return
        if start in spaces:
            pieces.append([" ", "", -1, -1])
        value = stripped[start:end]
        if not ruby and pieces and pieces[-1][1:] == ["", wi, gi]:
            pieces[-1][0] += value
        else:
            pieces.append([value, ruby, wi, gi])

    for a, b, kana, word, pos in tokens:
        if a < skip:
            continue
        if a in phrases and phrases[a][0] > b:
            b, kana = phrases[a]
            skip = b
            key = stripped[a:b] + "|" + kana
            word = (stripped[a:b], kana, *WORDS[key]) if key in WORDS else None
        elif a in word_at:
            b, word = word_at[a]
            skip = b
            kana = word[1]
        if word and word[0] == "直" and a and stripped[a - 1 : b] == "こじき":
            word = None
        wi = words.setdefault(word, len(words)) if word and a not in grammar_at else -1
        if KANJI.search(stripped[a:b]):
            kana = readings.get(stripped[a:b], kana) or unknown_reading(stripped[a:b])
            if wi >= 0 and word[0] == stripped[a:b] and word[1] != kana:
                key = word[0] + "|" + kana
                wi = (
                    words.setdefault((word[0], kana, *WORDS[key]), len(words))
                    if key in WORDS
                    else -1
                )
            x, y = a, b
            while x < y and kana and stripped[x] == kana[0]:
                x += 1
                kana = kana[1:]
            while y > x and kana and stripped[y - 1] == kana[-1]:
                y -= 1
                kana = kana[:-1]
            append(a, x, "", wi, grammar_at.get(a, -1))
            append(x, y, kana, wi, grammar_at.get(x, -1))
            a = y
        for i in range(a, b):
            append(i, i + 1, "", wi, grammar_at.get(i, -1))
    return fix_readings(pieces, words)


def add_particle(parts, grammar):
    meanings = {
        "は": "標示談話主題，讀作「わ」。",
        "を": "標示動作的受詞，讀作「お」。",
        "の": "連接兩個名詞，表示所屬或修飾關係。",
        "が": "標示句子的主語。",
    }
    for line in parts:
        for piece in line:
            term = piece[0].strip()
            if piece[2] < 0 and term in meanings:
                piece[3] = grammar.setdefault(
                    ("助詞「" + term + "」", "", 5, meanings[term]), len(grammar)
                )


def grade(row, lines, words, grammar):
    lengths = [len(re.sub(r"\s", "", s)) for s in lines]
    size = sum(lengths)
    avg = statistics.mean(lengths)
    kanji = len(KANJI.findall(row["text"])) / size
    difficulty = statistics.mean(5 - w[2] for w in words) if words else 0
    syntax = statistics.mean(5 - g[2] for g in grammar) if grammar else 0
    score = (
        (min(avg, 35) - 13) / 7
        + kanji * 4
        + min(1.8, size / 1100)
        + difficulty * 1.2
        + syntax * 0.8
        - 1
    )
    if size > 900:
        score += min(1.2, max(0, difficulty - 1) * 1.6)
    if any(note[2] <= 2 for note in grammar):
        score += 0.6
    hint = row.get("levelHint", "")
    if hint.startswith("Level "):
        tier = {"Start": 0, "0": 0, "1": 0, "2": 2, "3": 4, "4": 6, "5": 8}.get(
            hint.split()[-1], 0
        )
        score = tier + (score > tier + 0.6)
    if row["title"] == "三まいのおふだ" and hint == "Level 1":
        score = 1
    if row["source"] == "Dino Kids":
        score = max(2, min(3, round(score)))
    if row["source"] == "ゆめある":
        score = {"おおきなかぶ": 1, "うさぎとかめ": 2, "牛若丸": 4}.get(
            row["title"], score
        )
    if row["title"] == "よくばりなイヌ" and "/0_6/" in row["url"]:
        score = 2
    return LEVELS[min(9, max(0, round(score)))]


def dump(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    tmp.replace(path)


def inline_readings(raw):
    readings = {}
    for match in INLINE.finditer(raw):
        term, kana = match.groups()
        before = raw[max(0, match.start() - 12) : match.start()]
        if (
            before.endswith("お")
            and kana.startswith("お")
            and len(kana) > 1
            and term in ("銀", "清", "侍")
        ):
            kana = kana[1:]
        if len(kana) > 3 * len(term):
            if before.endswith(("ヶ", "ノ")):
                kana = (
                    kana.partition("が" if before.endswith("ヶ") else "の")[2] or kana
                )
            elif (
                before.endswith(("の", "が", "り", "き", "っ", "け", "い"))
                and before[-1] in kana[1:-1]
            ):
                kana = kana[:-1].rsplit(before[-1], 1)[1] + kana[-1]
            elif before.endswith("サル") and kana.startswith("さる"):
                kana = kana[2:]
        readings[term] = kana
    return readings


def study_notes(lines, readings):
    words, grammar = {}, {}
    parts = [annotate(line, words, grammar, readings) for line in lines]
    for column, table in ((2, words), (3, grammar)):
        entries = list(table)
        table.clear()
        for sentence in parts:
            for part in sentence:
                if part[column] >= 0:
                    part[column] = table.setdefault(entries[part[column]], len(table))
    if not grammar:
        add_particle(parts, grammar)
    return parts, words, grammar


def build():
    archive = load_archive()
    library, skipped, seen = [], [], set()
    translated = []
    (DATA / "articles").mkdir(exist_ok=True)
    for group in ["stories", "tadoku", "books", "fables"]:
        path = DATA / "raw" / (group + ".json")
        if not path.exists():
            continue
        for row in json.loads(path.read_text()):
            raw = re.sub(
                r"(?m)^.{0,24}公式ホームページ$",
                "",
                clean_source(row["text"], row["url"]),
            ).strip()
            raw = re.sub(
                r"[（(][^()（）\n]{0,24}→(?:[^()（）\n]|（[^（）]*）)*[)）]", "", raw
            )
            readings = inline_readings(raw)
            for term, kana in {
                "良寬": "りょうかん",
                "良寛": "りょうかん",
                "龗": "おかみ",
                "夫神岳": "おがみだけ",
                "桵葉川": "たらばがわ",
                "吉四六": "きっちょむ",
                "日下川": "くさかがわ",
                "学念": "がくねん",
            }.items():
                if term in raw:
                    readings[term] = kana
            text = INLINE.sub(r"\1", raw)
            key = re.sub(r"[\s、。！？「」]", "", text)
            lines = sentences(text)
            if (
                not row["title"]
                or len(lines) < 3
                or len(key) < 65
                or len(re.findall(r"[ぁ-ん一-龯]", text)) < 30
                or len(set(lines)) < 3
                or key in seen
            ):
                skipped.append(row["url"])
                continue
            seen.add(key)
            uid = hashlib.sha256(
                (row["url"] + "\n" + row["title"]).encode()
            ).hexdigest()[:14]
            parts, words, grammar = study_notes(lines, readings)
            level = grade(row, lines, words, grammar)
            item = {
                "id": uid,
                "title": row["title"],
                "source": row["source"],
                "url": row["url"],
                "level": level,
                "count": len(lines),
                "chars": len(key),
            }
            library.append(item)
            zh = matching(archive, uid, lines)
            if zh:
                translated.append(uid)
            dump(
                DATA / "articles" / (uid + ".json"),
                item
                | {
                    "lines": lines,
                    "zh": zh,
                    "parts": parts,
                    "words": list(words),
                    "grammar": list(grammar),
                },
            )
    library.sort(
        key=lambda x: PRIORITY.index(x["title"])
        if x["title"] in PRIORITY
        else len(PRIORITY)
    )
    assert library and len({a["id"] for a in library}) == len(library)
    report = {
        "total": len(library),
        "sources": Counter(a["source"] for a in library),
        "levels": Counter(a["level"] for a in library),
        "translations": coverage(library, translated, archive),
        "filtered": skipped,
    }
    print({k: v for k, v in report.items() if k != "filtered"})
    dump(DATA / "report.json", report)
    dump(DATA / "translated_ids.json", translated)
    dump(DATA / "index.json", library)


if __name__ == "__main__":
    build()
