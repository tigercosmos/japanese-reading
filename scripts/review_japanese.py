"""Compare every article with the offline source and check its Japanese annotations."""
if __name__ == "__main__":
    if __package__:
        from .budget import guard
    else:
        from budget import guard
    guard()


import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from itertools import zip_longest

if __package__:
    from .build import DATA, INLINE, sentences
    from .japanese_fixes import CORRECTIONS, clean_source
else:
    from build import DATA, INLINE, sentences
    from japanese_fixes import CORRECTIONS, clean_source


HAN = re.compile("[一-鿿㐀-䶿々]")
KANA = re.compile("[ぁ-ゖー]+")
ARTIFACT = re.compile(
    r"[�￼\x00-\x1f]|https?://|<[^>]+>|[0-9.]{16,}|--\d+$|\|\||タ方|タ食"
)
FRAGMENT = re.compile(r"[ぁ-ん]|[をがのにはへとで]。?")
READINGS = {
    "吉四六": "きっちょむ",
    "日下川": "くさかがわ",
    "お父さん": "おとうさん",
    "お母さん": "おかあさん",
    "お兄さん": "おにいさん",
    "お姉さん": "おねえさん",
    "仏さま": "ほとけさま",
    "四人": "よにん",
    "三匹": "さんびき",
    "二匹": "にひき",
    "六匹": "ろっぴき",
    "一本": "いっぽん",
    "三本": "さんぼん",
    "七月七日": "しちがつなのか",
    "一日中": "いちにちじゅう",
    "１日": "いちにち",
    "1日": "いちにち",
    "日曜日": "にちようび",
    "一分銀": "いちぶぎん",
    "一分金": "いちぶきん",
    "五分次郎": "ごぶじろう",
    "三十分": "さんじゅっぷん",
}
ANCHOR = re.compile("|".join(READINGS))


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def source_lines(row):
    text = clean_source(row["text"], row["url"])
    text = re.sub(r"(?m)^.{0,24}公式ホームページ$", "", text).strip()
    text = re.sub(
        r"[（(][^()（）\n]{0,24}→(?:[^()（）\n]|（[^（）]*）)*[)）]", "", text
    )
    return sentences(INLINE.sub(r"\1", text))


def check_parts(line, parts, article, totals):
    compact = "".join(line.split())
    segments = {}
    offset = 0
    spoken = ""
    for surface, ruby, wi, gi in parts:
        term = "".join(surface.split())
        segments[offset] = len(spoken)
        spoken += ruby or term
        offset += len(term)
        if ruby:
            totals["ruby"] += 1
            if not KANA.fullmatch(ruby):
                yield "invalid_ruby"
        elif HAN.search(term):
            yield "missing_ruby"
        if not (
            -1 <= wi < len(article["words"]) and -1 <= gi < len(article["grammar"])
        ):
            yield "note_index"
    segments[offset] = len(spoken)
    if "".join("".join(p[0] for p in parts).split()) != compact:
        yield "annotation_text"
        return
    for match in ANCHOR.finditer(compact):
        start, end = match.span()
        if (
            match[0] in ("1日", "１日")
            and start
            and (compact[start - 1].isdigit() or compact[start - 1] == "月")
        ):
            continue
        if start in segments and end in segments:
            totals["checked_readings"] += 1
            if spoken[segments[start] : segments[end]] != READINGS[match[0]]:
                yield "check_reading"


def review():
    totals, issues = Counter(), Counter()
    examples = defaultdict(list)

    def flag(kind, uid, index=None, line=None):
        issues[kind] += 1
        if len(examples[kind]) < 5:
            examples[kind].append({"article": uid, "sentence": index, "ja": line})

    sources = {}
    for group in ("stories", "tadoku", "books", "fables"):
        for row in load(DATA / "raw" / (group + ".json")):
            uid = hashlib.sha256(
                (row["url"] + "\n" + row["title"]).encode()
            ).hexdigest()[:14]
            if uid in sources:
                flag("duplicate_source", uid)
            sources[uid] = row
            totals["source_rows"] += 1
            if clean_source(row["text"], row["url"]) != row["text"]:
                totals["corrected_sources"] += 1
    for url in sorted(CORRECTIONS.keys() - {r["url"] for r in sources.values()}):
        flag("unknown_correction", url)

    filtered = set(load(DATA / "report.json")["filtered"])
    expected = {uid for uid, row in sources.items() if row["url"] not in filtered}
    index = {item["id"]: item for item in load(DATA / "index.json")}
    files = {p.stem: p for p in (DATA / "articles").glob("*.json")}
    for uid in sorted(expected ^ files.keys()):
        flag("file_coverage", uid)
    for uid in sorted(index.keys() ^ files.keys()):
        flag("index_coverage", uid)

    for uid, path in sorted(files.items()):
        article = load(path)
        totals["articles"] += 1
        lines = article["lines"]
        parts = article["parts"]
        totals["sentences"] += len(lines)
        if article["count"] != len(lines) or len(lines) != len(parts):
            flag("sentence_count", uid)
        if uid in sources:
            row = sources[uid]
            if article["id"] != uid or any(
                article[k] != row[k] for k in ("url", "title", "source")
            ):
                flag("metadata", uid)
            original = source_lines(row)
            if original != lines:
                first = next(
                    i
                    for i, pair in enumerate(zip_longest(original, lines))
                    if pair[0] != pair[1]
                )
                flag(
                    "source_mismatch",
                    uid,
                    first + 1,
                    lines[first] if first < len(lines) else None,
                )
        if any(article.get(k) != v for k, v in index.get(uid, {}).items()):
            flag("index_metadata", uid)
        text = "".join(lines)
        if text.count("「") != text.count("」"):
            flag("unbalanced_dialogue", uid)
        for i, line in enumerate(lines, 1):
            if ARTIFACT.search(line):
                flag("source_artifact", uid, i, line)
            if FRAGMENT.fullmatch(line):
                flag("check_fragment", uid, i, line)
            if i <= len(parts):
                for issue in check_parts(line, parts[i - 1], article, totals):
                    flag(issue, uid, i, line)
    return {
        "scope": "All raw sources and published Japanese lines, including annotation coverage. Selected readings are checked at token boundaries. Counts use one-based sentence numbers. This does not verify every pronunciation or compare against live web pages.",
        "totals": totals,
        "issues": issues,
        "examples": examples,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--stdout", action="store_true", help="Print JSON without writing a report"
    )
    args = parser.parse_args()
    result = review()
    report = json.dumps(result, ensure_ascii=False, indent=2)
    if args.stdout:
        print(report)
    else:
        (DATA / "review_japanese.json").write_text(report + "\n", encoding="utf-8")
        print(result["totals"])
        print(result["issues"])
