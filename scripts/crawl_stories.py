"""Collect Japanese reading texts from three public story catalogs."""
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
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup


CATALOGS = {
    "ゆめある": "https://www.yumearu-ehon.com/stories/",
    "あかえほ": "https://akaeho.net/category/storybooks/",
    "Dino Kids": "https://dino-kids.com/ja/stories",
}
YUMEARU_PRIORITY = "https://www.yumearu-ehon.com/stories/3357/"
OUTPUT = Path(__file__).resolve().parents[1] / "data" / "raw"
USER_AGENT = "JapaneseReadingCatalog/1.0"
JAPANESE = re.compile(r"[ぁ-ヿ一-龯]")
BABY_AUDIENCE = re.compile(r"赤ちゃんをあやす|[01０１]歳児向け|[01０１]才児向け")
SENTENCE_END = re.compile(r"[。！？!?]+")
AKA_TERMS = "https://akaeho.net/terms/"


def clean(node):
    for annotation in node.select("rt, rp, script, style"):
        annotation.decompose()
    for br in node.select("br"):
        br.replace_with(" ")
    return " ".join(node.get_text().split())


def extract(source, soup):
    if source == "Dino Kids":
        title = soup.select_one("main.story h1")
        paragraphs = soup.select(".story-text > p")
        return [(clean(title), "", [clean(p) for p in paragraphs])] if title else []

    page_heading = soup.select_one("main h1.hB")
    if not page_heading:
        return []
    page_title = clean(page_heading)
    sections = {}
    for heading in soup.select("main h2, main h3, main h4"):
        label = heading.get_text(strip=True)
        if not (label.endswith("本文") or label.startswith("日本語訳")):
            continue
        paragraphs = []
        for sibling in heading.next_siblings:
            if sibling.name in {"h2", "h3", "h4"}:
                break
            if sibling.name == "p":
                text = clean(sibling)
                if JAPANESE.search(text):
                    paragraphs.append(text)
        if not paragraphs:
            continue
        name = page_title
        if heading.name == "h3" and heading.parent.get("id", "").startswith("detail"):
            chapter = heading.parent.parent.find_previous_sibling("h2")
            if chapter:
                chapter_name = clean(chapter)
                if chapter_name not in {"ピアノ弾き語り", "朗読", "詩の朗読", "読み聞かせ"}:
                    name = chapter_name
        rank = (not label.startswith("日本語訳"), sum(map(len, paragraphs)))
        if name not in sections or rank > sections[name][0]:
            sections[name] = rank, heading.parent.get("id"), paragraphs

    if len(sections) == 1:
        _, _, paragraphs = next(iter(sections.values()))
        return [(page_title, "", paragraphs)]
    return [
        (name, f"#{anchor}" if anchor else "", paragraphs)
        for name, (_, anchor, paragraphs) in sections.items()
    ]


def crawl(source, catalog):
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    robots_url = urljoin(catalog, "/robots.txt")
    robots = RobotFileParser()
    report = {"catalog": catalog, "pages": [], "skips": [], "failures": [], "urls": []}
    records = []

    def request(url):
        time.sleep(0.45)
        response = session.get(url, timeout=20)
        response.raise_for_status()
        return response

    def fetch(url):
        if not robots.can_fetch(USER_AGENT, url):
            report["skips"].append({"url": url, "reason": "robots.txt"})
            return None
        try:
            return BeautifulSoup(request(url).text, "lxml")
        except requests.RequestException as error:
            report["failures"].append({"url": url, "reason": str(error)})
            return None

    try:
        robots.parse(request(robots_url).text.splitlines())
    except requests.RequestException as error:
        report["failures"].append({"url": robots_url, "reason": str(error)})
        return records, report

    pages = [catalog]
    urls = [YUMEARU_PRIORITY] if source == "ゆめある" else []
    for page in pages:
        soup = fetch(page)
        if soup is None:
            continue
        report["pages"].append(page)
        selector = "main .list > a.entry-card-wrap[href]" if source == "あかえほ" else "main a[href]"
        for tag in soup.select(selector):
            url = urljoin(page, tag["href"])
            host = urlsplit(url).netloc
            path = urlsplit(url).path
            if host != urlsplit(catalog).netloc:
                continue
            if source == "あかえほ":
                story = bool(re.fullmatch(r"/[^/]+/", path))
            elif source == "Dino Kids":
                story = bool(re.fullmatch(r"/ja/stories/[^/]+", path))
            else:
                story = bool(re.fullmatch(r"/stories/\d+/", path))
            if story and url not in urls:
                urls.append(url)
        for tag in soup.select("a[href]"):
            url = urljoin(page, tag["href"])
            if re.fullmatch(re.escape(catalog) + r"page/\d+/", url) and url not in pages:
                pages.append(url)

    report["urls"] = urls
    for url in urls:
        if source == "あかえほ":
            report["skips"].append(
                {"url": url, "reason": "site terms restrict AI ingestion", "reference": AKA_TERMS}
            )
            continue
        soup = fetch(url)
        if soup is None:
            continue
        description = soup.select_one("main > p.center")
        if description and BABY_AUDIENCE.search(description.get_text(strip=True)):
            report["skips"].append({"url": url, "reason": "baby audience"})
            continue
        articles = extract(source, soup)
        if not articles:
            report["skips"].append({"url": url, "reason": "no published Japanese story text"})
        for title, fragment, paragraphs in articles:
            story_url = url + fragment
            body = "\n".join(p for p in paragraphs if JAPANESE.search(p))
            if len(SENTENCE_END.findall(body)) <= 2:
                report["skips"].append({
                    "url": story_url,
                    "title": title,
                    "reason": "two or fewer sentence endings",
                })
                continue
            records.append({"title": title, "source": source, "url": story_url, "text": body})

    report["count"] = len(records)
    print(f"{source}: kept {len(records)} stories across {len(urls)} catalog URLs", flush=True)
    return records, report


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    records = []
    report = {}
    with ThreadPoolExecutor(max_workers=1) as pool:
        futures = {source: pool.submit(crawl, source, url) for source, url in CATALOGS.items()}
        for source, future in futures.items():
            items, report[source] = future.result()
            records.extend(items)
    for name, data in (("stories", records), ("stories_report", report)):
        (OUTPUT / f"{name}.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )


if __name__ == "__main__":
    main()
