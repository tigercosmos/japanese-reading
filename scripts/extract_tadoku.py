if __name__ == "__main__":
    if __package__:
        from .budget import guard
    else:
        from budget import guard
    guard()

import json
import re
import unicodedata
from pathlib import Path
from collections import Counter

from crawl_tadoku import CACHE, OUT


def extract(pages):
    body = pages[2:-2]
    if body and "多読の読み方" in "".join(t for _, t in body[0]):
        body = body[1:]
    sizes = Counter()
    for page in body:
        for size, text in page:
            if re.search("[一-龥ぁ-んァ-ヶ]", text):
                sizes[size] += len(text)
    if not sizes:
        return ""
    main = sizes.most_common(1)[0][0]
    lines = []
    for number, page in enumerate(body, 1):
        text = "".join(t for size, t in page if size > main * 0.74).replace("￼", "")
        text = unicodedata.normalize("NFKC", text).replace("!", "！").replace("?", "？")
        if not re.search("[ぁ-ん一-龥]", text):
            continue
        text = re.sub(
            r"^(?:--)?" + str(number) + r"(?![0-9月日人年時本回つ])", "", text.strip()
        )
        text = re.sub(
            r"(?<=[。？！」「〜い])(?:--)?" + str(number) + r"$", "", text.strip()
        )
        text = re.sub(r"[─ー―－-]+\s*\d+\s*[─ー―－-]+|[│]+|\s+", "", text)
        text = re.sub(r"(?<=[。？！」「〜い])(?:--)?" + str(number) + r"$", "", text)
        if re.search(
            "発行[：年月0-9]|発行日|多読の読み方|多言語多読|[0-9]年[0-9]+月[0-9]+日発行",
            text,
        ):
            break
        if re.search(r"https?://|www\.|この本の中のイラスト|＝[a-z]+|写真提供", text):
            continue
        if text:
            lines.append(text)
    return "\n".join(lines)


if __name__ == "__main__":
    transcriptions = Path("data/transcriptions.json")
    manual = json.loads(transcriptions.read_text()) if transcriptions.exists() else {}
    books, skipped = [], []
    for item in json.loads((CACHE / "catalog.json").read_text()):
        key = item["url"].split("/")[-2]
        if item.get("reason"):
            skipped.append(item)
            continue
        text = manual.get(key) or extract(
            json.loads((CACHE / (key + ".json")).read_text())
        )
        text = re.split(r"平和=peace|シャルル・ペローCharlesPerrault", text)[0].strip()
        if re.match(
            r"(くるみもち|北海道$|雨$|あれは何|白い？|チワワの花すけ〜お花見|これは何でしょう|花と色|にほんごえほん|日本の城|ようこそ別府|別府観光の父|ポール・ジャクレー|チワワの花すけ～帽子)",
            item["title"],
        ):
            skipped.append(
                item | {"reason": "image-dependent or interleaved readings / credits"}
            )
            continue
        if text.count("�") <= 2:
            text = text.replace("�", "")
        if len(text) < 85 or len(re.findall(r"[。！？!?]+", text)) < 3 or "�" in text:
            skipped.append(
                item | {"reason": "image, short, or insufficient extractable Japanese"}
            )
            continue
        books.append(
            item | {"text": text, "method": "transcription" if key in manual else "PDF"}
        )
    (OUT / "tadoku.json").write_text(json.dumps(books, ensure_ascii=False, indent=2))
    (OUT / "tadoku_report.json").write_text(
        json.dumps(
            {"included": len(books), "skipped": skipped}, ensure_ascii=False, indent=2
        )
    )
    print(len(books), len(skipped))
