"""Keep translations paired with the exact revision of an article."""

if __name__ == "__main__":
    if __package__:
        from .budget import guard
    else:
        from budget import guard
    guard()

import hashlib
import json
from collections import Counter
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
ARCHIVE = DATA / "translations.json"


def revision(lines):
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def load_archive():
    return json.loads(ARCHIVE.read_text()) if ARCHIVE.exists() else {}


def matching(archive, uid, lines):
    record = archive.get(uid, {})
    if record.get("hash") == revision(lines) and len(record["zh"]) == len(lines):
        return record["zh"]
    return []


def coverage(catalog, published, archive):
    ready = set(published)
    counts = Counter()
    sentences = 0
    for item in catalog:
        uid = item["id"]
        if uid in ready:
            counts[archive[uid]["review"]] += 1
            sentences += item["count"]
    return {
        "articles": sum(counts.values()),
        "sentences": sentences,
        "total_sentences": sum(item["count"] for item in catalog),
        "articles_by_reviewer": counts,
    }
