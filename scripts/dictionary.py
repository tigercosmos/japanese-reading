"""Build Japanese headword and reading pairs with traditional Chinese short glosses."""
if __name__ == "__main__":
    if __package__:
        from .budget import guard
    else:
        from budget import guard
    guard()


import json
import re
from pathlib import Path

import requests
from opencc import OpenCC

CACHE = Path(".cache")
CACHE.mkdir(exist_ok=True)
SOURCES = {
    "jlpt": "https://raw.githubusercontent.com/Bluskyo/JLPT_Vocabulary/HEAD/data/vocab/results/JLPT_vocab_ALL.json",
    "zh": "https://raw.githubusercontent.com/lxl66566/Japanese-Chinese-thesaurus/HEAD/final.json",
}


def load(key):
    path = CACHE / (key + ".json")
    if not path.exists():
        r = requests.get(SOURCES[key], timeout=45)
        r.raise_for_status()
        path.write_bytes(r.content)
    return json.loads(path.read_text())


if __name__ == "__main__":
    convert = OpenCC("s2tw").convert
    zh = load("zh")
    rows = {}
    for word, items in load("jlpt").items():
        meaning = zh.get(word, "")
        if "【" in meaning:
            meaning = meaning.rsplit("】", 1)[-1]
        else:
            meaning = re.sub(r"^[（(][^）)]+[）)]\s*(?:\S+\s+)?", "", meaning)
        meaning = re.split(r"[；;。\n]", meaning.strip())[0].strip()
        if not meaning or len(meaning) > 38 or not re.search("[一-龥]", meaning):
            continue
        for item in sorted(items, key=lambda x: x["level"]):
            reading = item["reading"] or word
            rows[word + "|" + reading] = [item["level"], convert(meaning)]
    Path("data/words.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1))
