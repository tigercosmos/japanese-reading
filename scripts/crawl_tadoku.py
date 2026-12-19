"""Download the free reader catalog for private study. Never republish the extracted texts."""
if __name__ == "__main__":
    if __package__:
        from .budget import guard
    else:
        from budget import guard
    guard()


import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin

import pymupdf
import requests
from bs4 import BeautifulSoup

BASE = "https://tadoku.org/japanese/"
CACHE = Path(".cache/tadoku")
CACHE.mkdir(exist_ok=True, parents=True)
OUT = Path("data/raw")
OUT.mkdir(exist_ok=True, parents=True)


def get(url, filename):
    path = CACHE / filename
    if not path.exists():
        time.sleep(0.45)
        r = requests.get(url, timeout=35)
        r.raise_for_status()
        path.write_bytes(r.content)
    return path.read_bytes()


def fetch(url):
    key = url.split("/")[-2]
    record = {"url": url, "source": "にほんごたどく（NPO 多言語多読）"}
    try:
        page = BeautifulSoup(get(url, key + ".html"), "lxml")
        record["title"] = page.title.text.split(" - にほんご")[0].strip()
        hint = re.search(r"Level\s*(Start|[0-5])", page.get_text(" ", strip=True))
        if hint:
            record["levelHint"] = hint.group()
        pdf = next(
            (a["href"] for a in page.select('a[href*=".pdf"]') if "印刷" not in a.text),
            None,
        )
        if not pdf:
            return record | {"reason": "no ebook PDF"}
        record["pdf"] = urljoin(url, pdf)
        data = get(record["pdf"], key + ".pdf")
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            pages = [
                [
                    (round(s["size"], 1), s["text"])
                    for b in p.get_text("dict", flags=0)["blocks"]
                    for line in b.get("lines", [])
                    for s in line["spans"]
                ]
                for p in doc
            ]
        (CACHE / (key + ".json")).write_text(json.dumps(pages, ensure_ascii=False))
        return record
    except Exception as e:
        return record | {"reason": str(e)}


if __name__ == "__main__":
    catalog = BeautifulSoup(get(BASE + "free-books/", "index.html"), "lxml")
    urls = [
        BASE + "book/" + key + "/" for key in ["4157", "8688", "4159", "47818", "5451"]
    ]
    urls += [a["href"].split("#")[0] for a in catalog.select('a[href*="/book/"]')]
    with ThreadPoolExecutor(1) as pool:
        records = []
        for rec in pool.map(fetch, dict.fromkeys(urls)):
            records.append(rec)
            print(len(records), rec.get("title"), rec.get("reason", ""), flush=True)
            (CACHE / "catalog.json").write_text(
                json.dumps(records, ensure_ascii=False, indent=2)
            )
