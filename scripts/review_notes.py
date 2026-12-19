"""Audit the notes served from data/articles. Run after scripts/build.py."""
if __name__ == "__main__":
    if __package__:
        from .budget import guard
    else:
        from budget import guard
    guard()


import json
import re
from collections import Counter, defaultdict
from itertools import groupby
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
KANA = re.compile("[ぁ-ゖー]+")
HAN = re.compile("[一-龯々]")
NUMERAL = re.compile("[〇零一二三四五六七八九十百千万０-９0-9]$")
EXAMPLES = (
    "こう|こう",
    "実|じつ",
    "音|おと",
    "元|もと",
    "額|ひたい",
    "吐く|つく",
    "社|やしろ",
)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check_note(note, vocabulary):
    term, reading, level, meaning = note
    if (
        not term
        or level not in range(1, 6)
        or not HAN.search(meaning)
        or "�" in meaning
    ):
        return "invalid_fields"
    if vocabulary and not KANA.fullmatch(reading):
        return "invalid_kana"
    if not vocabulary and reading:
        return "unexpected_grammar_reading"
    if re.search(r"［[^］]*～[^］]*］|【[^】]*】", meaning):
        return "dictionary_markup"


def check_word(term, reading, surface, sound, left, right):
    if term == surface and reading != sound:
        return "headword_ruby_disagreement"
    if term == "一日" and reading == "ついたち" and not left.endswith("月"):
        return "first_of_month_or_one_day"
    if term == "文" and reading == "ぶん" and NUMERAL.search(left):
        return "currency_mon"
    if term == "仏" and reading == "ふつ" and right.startswith(("さま", "様")):
        return "hotoke_sama"
    if term == "直" and left.endswith("こ") and surface == "じき":
        return "kojiki_split"
    if term == "下" and surface == "げ" and right.startswith("たばこ"):
        return "getabako_split"
    if term == "空" and surface == "カラ" and right.startswith("カラ"):
        return "karakara_split"


def check_grammar(term, surface, sound, left):
    if term in ("～とき", "～ときに") and sound.startswith("じ"):
        return "clock_hour_as_toki"
    if (
        term == "～ても"
        and surface == "でも"
        and left.endswith(("これ", "それ", "何", "誰", "いつ", "どこ"))
    ):
        return "demo_after_pronoun"
    if term == "～そうだ" and (not left or left[-1] in "「、。！？」・"):
        return "standalone_sou"
    if term == "～たい" and surface[-1] in "。！？」":
        return "punctuation_in_tai"


def review():
    base = read_json(DATA / "words.json")
    for row in (DATA / "supplement.tsv").read_text().splitlines():
        term, kana, level, meaning = row.split("\t")
        base[f"{term}|{kana}"] = [int(level), meaning]
    changes = read_json(DATA / "note_corrections.json")
    grammar = {}
    for row in (DATA / "grammar.tsv").read_text().splitlines():
        level, term, meaning, _ = row.split("\t")
        grammar[term] = [int(level), meaning]

    totals, changed, counts = Counter(), Counter(), Counter()
    examples = defaultdict(list)
    distinct = {"words": set(), "grammar": set()}

    for path in sorted((DATA / "articles").glob("*.json")):
        article = read_json(path)
        totals["articles"] += 1
        totals["sentences"] += len(article["lines"])

        def flag(kind, term, index=None):
            counts[kind] += 1
            if len(examples[kind]) < 4:
                examples[kind].append(
                    {"article": path.stem, "sentence": index, "term": term}
                )

        for column, field in enumerate(("words", "grammar"), 2):
            notes = article[field]
            totals[field] += len(notes)
            used = set()
            for note in notes:
                term, reading, level, meaning = note
                distinct[field].add(tuple(note))
                issue = check_note(note, field == "words")
                if issue:
                    flag(issue, term)
                if field == "words":
                    key = f"{term}|{reading}"
                    if key in changes:
                        changed[key] += 1
                        if changes[key] != [level, meaning]:
                            flag("stale_gloss", key)
                elif not term.startswith("助詞「") and grammar.get(term) != [
                    level,
                    meaning,
                ]:
                    flag("stale_grammar", term)

            for number, pieces in enumerate(article["parts"], 1):
                text = "".join(p[0] for p in pieces)
                pos = 0
                for idx, group in groupby(pieces, key=lambda part: part[column]):
                    parts = list(group)
                    start = pos
                    pos += sum(len(p[0]) for p in parts)
                    if idx == -1:
                        continue
                    if not 0 <= idx < len(notes):
                        flag("invalid_link", text[start:pos], number)
                        continue
                    used.add(idx)
                    totals[field + "_spans"] += 1
                    term, reading = notes[idx][:2]
                    surface = text[start:pos]
                    sound = "".join(p[1] or p[0] for p in parts)
                    left, right = text[:start].rstrip(), text[pos:].lstrip()
                    if field == "words":
                        issue = check_word(term, reading, surface, sound, left, right)
                    else:
                        issue = check_grammar(term, surface, sound, left)
                    if issue:
                        flag(issue, term, number)
            for idx in sorted(set(range(len(notes))) - used):
                flag("unused_" + field, notes[idx][0])

    for field, entries in distinct.items():
        totals["distinct_" + field] = len(entries)
    return {
        "scope": "逐篇檢查 data/articles/*.json 的詞彙、文法和連結。句號從 1 起算，空值表示整篇的詞條。",
        "counts": totals,
        "corrections": {
            "definitions": len(changes),
            "present_in_articles": len(changed),
            "article_entries": sum(changed.values()),
            "examples": {
                key: {
                    "source": base[key][1],
                    "revised": changes[key][1],
                    "articles": changed[key],
                }
                for key in EXAMPLES
            },
        },
        "flags": {
            key: {"count": n, "examples": examples[key]}
            for key, n in sorted(counts.items())
        },
        "limits": [
            "詞條和文法筆數按篇加總。spans 是連續指向同一註解的片段，並非精確詞頻。",
            "人工抽查高頻詞、多音字、易混詞義和文法例句。保留原有的估計級數。",
            "讀音比對只核對表記等於詞條的片段，另檢查部分易錯語境。變形、專名、同音詞與語境仍可能誤判。",
            "列出的語境疑點需要逐例判讀。未列出疑點不代表每句都經人工確認。",
        ],
    }


if __name__ == "__main__":
    report = review()
    (DATA / "review_notes.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(report["counts"])
    print({key: f["count"] for key, f in report["flags"].items()})
