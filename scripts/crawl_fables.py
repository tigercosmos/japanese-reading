"""Collect attributed 福娘童話集 stories for local personal study."""
if __name__ == "__main__":
    if __package__:
        from .budget import guard
    else:
        from budget import guard
    guard()

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
from itertools import zip_longest
import json
from pathlib import Path
import re
from threading import Lock, local
from time import monotonic, sleep
import unicodedata
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

from bs4 import BeautifulSoup, NavigableString
import requests


BASE = "https://hukumusume.com/douwa/"
SOURCE = "福娘童話集"
COLLECTIONS = ("aesop", "jap", "world", "minwa", "minwa2", "kobanashi", "kaidan")
DAILY = re.compile(r"/douwa/pc/(" + "|".join(COLLECTIONS) + r")/(?:\d\d|sonota)/[^/]+\.html?$")
PRIORITY = (
    "0_6/aesop_pc/01/01.htm",
    "betu/aesop/01/01.htm",
    "eto/inu/html/04.htm",
    "eto/inoshishi/html/03.htm",
    "pc/aesop/01/07.htm",
)
VARIANTS = {
    "pc/aesop/01/01.htm": PRIORITY[0],
    "betu/aesop/01/01.htm": PRIORITY[0],
    "eto/inu/html/04.htm": PRIORITY[0],
}
JAPANESE = re.compile(r"[ぁ-ヿ一-龯]")
SENTENCE = re.compile(r"[。！？!?]+")
START_END = re.compile(r"^(?:[（(]\s*)?(?:おしまい|おわり|お終い|終わり|終り|完|♪\s*ちゃんちゃん)[。)）\s]*$")
META = re.compile(r"^(?:※|→|←|♪|GIF|イラスト[ :　0-9０-９]|イラストのかくし|読者の「.+」さんの投稿作品|知っているようで知らない日本昔話を、ゆっくりの解説で|字幕|投稿者|朗読[ :　]|音声[ :　]|制作[ :　]|かくしキャラ|メッセージカード|https?://)")
TRANSLATION = re.compile(r"(?:_(?:[jecfk]|[jeckf]{2}|jh2?|hj|jt|j&h|kata|english)(?:_[a-z]+)?|(?<=\d)(?:jh|jc|cj|ej|je))\.html?$", re.I)
AGENT = "LocalJapaneseReadingStudy/1.0"
THREAD = local()
LOCK = Lock()
next_request = 0.0
interval = 0.19
ROBOTS = RobotFileParser()


def fetch(url):
    global next_request
    if not ROBOTS.can_fetch(AGENT, url):
        raise ValueError("Disallowed by robots.txt")
    if not hasattr(THREAD, "session"):
        THREAD.session = requests.Session()
        THREAD.session.headers["User-Agent"] = AGENT
    for attempt in range(2):
        with LOCK:
            sleep(max(0, next_request - monotonic()))
            next_request = monotonic() + interval
        response = THREAD.session.get(url, timeout=(7, 15))
        if response.status_code not in (429, 502, 503, 504) or attempt:
            response.raise_for_status()
            return parse_page(response.content)
        with LOCK:
            retry_after = response.headers.get("Retry-After", "")
            next_request = max(next_request, monotonic() + (int(retry_after) if retry_after.isdecimal() else 5))
    raise AssertionError("Unreachable")


def parse_page(content):
    header = content[:2000].lower()
    if re.search(rb"charset\s*=\s*['\"]?(?:shift[_-]?jis|windows-31j|cp932)", header):
        return BeautifulSoup(content.decode("cp932", errors="replace"), "lxml")
    soup = BeautifulSoup(content, "lxml")
    if soup.title is None and soup.original_encoding in ("shift_jis", "windows-1252"):
        return BeautifulSoup(content.decode("cp932", errors="replace"), "lxml")
    return soup


def clean_url(base, href):
    url = urlsplit(urljoin(base, href))
    if url.hostname not in ("hukumusume.com", "www.hukumusume.com"):
        return ""
    return "https://hukumusume.com" + url.path.replace("/douwa/PC/", "/douwa/pc/")


def links(soup, url):
    for a in soup.find_all("a", href=True):
        dest = clean_url(url, a["href"])
        if dest:
            yield dest


def line_text(node):
    for tag in node.find_all(["rt", "rp", "script", "style", "audio", "video", "iframe", "noscript"]):
        tag.decompose()
    for tag in node.find_all("br"):
        tag.replace_with(NavigableString("\n"))
    for tag in node.find_all(["p", "div", "tr", "blockquote"]):
        tag.insert_before(NavigableString("\n"))
        tag.append(NavigableString("\n"))
    return [re.sub(r"[ \t\u00a0]+", " ", line) for line in node.get_text().splitlines()]


def sentence_count(paragraphs):
    total = 0
    for paragraph in paragraphs:
        total += len(SENTENCE.findall(paragraph))
        if paragraph.endswith(("」", "』")):
            tail = SENTENCE.split(paragraph.rstrip("」』"))[-1]
            total += int(bool(JAPANESE.search(tail)))
    return total


def story(soup):
    title = re.split(r"\s*[＜<｜|]\s*", soup.title.get_text(" ", strip=True), maxsplit=1)[0] if soup.title else ""
    if not title or not JAPANESE.search(title):
        return None, "missing_title"
    if re.search(r"(?:^|[^0-9０-９])[01０１]\s*[歳才児]", soup.title.get_text()):
        return None, "baby_age"
    article = soup.select_one(".story-content-paragraphs")
    if article is not None:
        paragraphs = [line.strip() for line in line_text(article) if JAPANESE.search(line) and not META.search(line.strip())]
        if sentence_count(paragraphs) <= 2:
            return None, "too_short"
        return {"title": title, "text": "\n".join(paragraphs)}, None
    ends = soup.find_all(string=lambda s: s and START_END.fullmatch(s.strip()) is not None)
    sections = [(end.find_parent("td"), end) for end in ends]
    if not sections:
        sections = [(soup.select_one('td[width="619"][valign="top"]'), None)]
    for cell, end in sections:
        if cell is None:
            continue
        paragraphs = []
        found_end = False
        for child in list(cell.children):
            if getattr(child, "name", None):
                if child.name in ("script", "iframe", "table", "center", "form"):
                    continue
                if child.get("align", "").lower() == "center" and end not in child.descendants:
                    continue
                lines = line_text(child)
            else:
                lines = str(child).splitlines()
            for raw_line in lines:
                line = raw_line.strip()
                if START_END.fullmatch(line):
                    found_end = True
                    break
                if not line:
                    continue
                if META.search(line) or not JAPANESE.search(line):
                    continue
                if not paragraphs and not (raw_line.lstrip(" \t").startswith("　") or SENTENCE.search(line) or line.startswith(("「", "（", "むかし", "昔"))):
                    continue
                paragraphs.append(line)
            if found_end:
                break
        if end is not None and not found_end:
            continue
        text = "\n".join(paragraphs)
        if sentence_count(paragraphs) <= 2:
            return None, "too_short"
        return {"title": title, "text": text}, None
    return None, "story_body_unrecognized"


def normalized(text):
    folded = unicodedata.normalize("NFKC", text)
    folded = "".join(chr(ord(char) - 96) if "ァ" <= char <= "ヶ" else char for char in folded)
    return re.sub(r"[\W_]+", "", folded)


def fingerprint(text):
    return hashlib.sha256(normalized(text).encode()).hexdigest()


def trigrams(text):
    text = normalized(text)
    return Counter(text[i:i + 3] for i in range(len(text) - 2))


def deduplicate_variants(rows, skips):
    similar_titles = defaultdict(list)
    retained = []
    replaced = {}
    fingerprints = {}
    title_keys = {
        row["url"]: normalized(re.split(r"[\s（(]", row["title"], maxsplit=1)[0])
        for row in rows
    }
    title_counts = Counter(title_keys.values())
    for row in rows:
        title_key = title_keys[row["url"]]
        signature = fingerprint(row["text"])
        if signature in fingerprints:
            kept = fingerprints[signature]
            replaced[row["url"]] = kept
            skips[row["url"]] = {"reason": "same_text", "kept": kept}
            continue
        if title_counts[title_key] < 2:
            retained.append(row)
            fingerprints[signature] = row["url"]
            continue
        grams = trigrams(row["text"])
        for earlier, prior in similar_titles[title_key]:
            overlap = (grams & prior).total()
            if (2 * overlap) / max(1, grams.total() + prior.total()) >= 0.52:
                replaces = earlier["url"]
                replaced[row["url"]] = replaces
                skips[row["url"]] = {"reason": "same_title_and_story_variant", "kept": replaces}
                break
        else:
            retained.append(row)
            fingerprints[signature] = row["url"]
            similar_titles[title_key].append((row, grams))
    for item in skips.values():
        if item.get("kept") in replaced:
            item["kept"] = replaced[item["kept"]]
    return retained


def collection_for(url):
    match = DAILY.fullmatch(url.removeprefix("https://hukumusume.com"))
    return match[1] if match else "priority"


def dump(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def load_page(url):
    try:
        return url, fetch(url), None
    except (requests.RequestException, ValueError) as error:
        return url, None, str(error)


def discover(pool, report):
    priorities = [BASE + path for path in PRIORITY]
    indexes = [BASE + f"pc/{collection}/index.html" for collection in COLLECTIONS]
    lists = {}
    candidates = dict.fromkeys(priorities)
    for url, soup, error in pool.map(load_page, indexes):
        if error:
            report["failures"][url] = error
            continue
        for dest in links(soup, url):
            if dest.startswith(url.rsplit("/", 1)[0] + "/itiran/"):
                lists[dest] = None
    for url, soup, error in pool.map(load_page, lists):
        if error:
            report["failures"][url] = error
            continue
        report["indexes"].append(url)
        for dest in links(soup, url):
            if DAILY.fullmatch(dest.removeprefix("https://hukumusume.com")):
                candidates[dest] = None
    return list(candidates)


def main():
    global interval
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interval", type=float, default=0.19, help="Minimum seconds between requests")
    parser.add_argument("--resume", action="store_true", help="Continue from the existing checkpoint")
    parser.add_argument("--recheck", action="store_true", help="Retry failed and unrecognized pages when resuming")
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parents[1] / "data/raw")
    args = parser.parse_args()
    if args.recheck and not args.resume:
        parser.error("--recheck requires --resume")
    interval = max(0.19, args.interval)
    robots = requests.get(urljoin(BASE, "/robots.txt"), timeout=15)
    if robots.status_code != 404:
        robots.raise_for_status()
        ROBOTS.parse(robots.text.splitlines())
        interval = max(interval, ROBOTS.crawl_delay(AGENT) or 0)
    else:
        ROBOTS.allow_all = True
    args.output.mkdir(parents=True, exist_ok=True)
    report_path = args.output / "fables_report.json"
    output_path = args.output / "fables.json"
    report = {
        "source": SOURCE,
        "usage_notice": BASE + "link_keisai.htm",
        "indexes": [],
        "failures": {},
        "skips": {},
        "collections": {},
        "status": "running",
    }
    rows = []
    fingerprints = {}
    counts = Counter()
    if args.resume and report_path.exists() and output_path.exists():
        report = json.loads(report_path.read_text(encoding="utf-8"))
        rows = json.loads(output_path.read_text(encoding="utf-8"))
        fingerprints.update((fingerprint(row["text"]), row["url"]) for row in rows)
        counts.update(collection_for(row["url"]) for row in rows)
        report["status"] = "running"
        if args.recheck:
            report["failures"] = {url: error for url, error in report["failures"].items() if url not in report.get("candidateUrls", [])}
            retryable = {"missing_title", "story_body_unrecognized", "too_short"}
            report["skips"] = {url: item for url, item in report["skips"].items() if item["reason"] not in retryable}

    def checkpoint():
        report["accepted"] = len(rows)
        report["skipCounts"] = dict(Counter(value["reason"] for value in report["skips"].values()))
        report["storyFailures"] = sum(url in candidate_set for url in report["failures"])
        report["processed"] = len(rows) + len(report["skips"]) + report["storyFailures"]
        report["collections"] = dict(counts)
        report["coverage"] = {
            "collectionIndexes": [BASE + f"pc/{name}/index.html" for name in COLLECTIONS],
            "listingCount": len(report["indexes"]),
            "scope": "Daily and supplemental story listings reachable from the seven collection indexes; explicitly referenced standalone pages are also included.",
        }
        dump(output_path, rows)
        dump(report_path, report)

    with ThreadPoolExecutor(max_workers=1) as pool:
        if "candidateUrls" not in report:
            report["indexes"] = []
            report["candidateUrls"] = discover(pool, report)
        candidates = report["candidateUrls"]
        queues = {name: [] for name in COLLECTIONS}
        priorities = [url for url in candidates if not DAILY.fullmatch(url.removeprefix("https://hukumusume.com")) or url.removeprefix(BASE) in PRIORITY]
        for url in candidates:
            if url not in priorities:
                queues[url.removeprefix(BASE + "pc/").split("/", 1)[0]].append(url)
        candidates = priorities + [url for group in zip_longest(*queues.values()) for url in group if url]
        report["candidates"] = len(candidates)
        candidate_set = set(candidates)
        done = {row["url"] for row in rows} | set(report["skips"]) | set(report["failures"])
        wanted = []
        for url in candidates:
            canonical = VARIANTS.get(url.removeprefix(BASE))
            if canonical:
                report["skips"][url] = {"reason": "named_variant", "kept": BASE + canonical}
            elif TRANSLATION.search(url):
                report["skips"][url] = {"reason": "language_variant"}
            elif url not in done:
                wanted.append(url)
        checkpoint()
        for i, (url, soup, error) in enumerate(pool.map(load_page, wanted), 1):
            if error:
                report["failures"][url] = error
            else:
                row, reason = story(soup)
                if reason:
                    report["skips"][url] = {"reason": reason}
                elif (key := fingerprint(row["text"])) in fingerprints:
                    report["skips"][url] = {"reason": "same_text", "kept": fingerprints[key]}
                else:
                    fingerprints[key] = url
                    counts[collection_for(url)] += 1
                    row.update(source=SOURCE, url=url)
                    if url == BASE + PRIORITY[0]:
                        row["levelHint"] = "N5–N4"
                    rows.append(row)
            if i % 50 == 0:
                print(f"{i}/{len(wanted)} pages processed, {len(rows)} stories", flush=True)
                checkpoint()
    for row in rows:
        row["text"] = "\n".join(line for line in row["text"].splitlines() if not META.search(line))
    rows = deduplicate_variants(rows, report["skips"])
    counts = Counter(collection_for(row["url"]) for row in rows)
    report["status"] = "complete"
    checkpoint()


if __name__ == "__main__":
    main()
