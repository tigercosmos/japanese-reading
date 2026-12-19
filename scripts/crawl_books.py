"""Collect the Japanese reading entries reachable from the six assigned catalogs."""
if __name__ == "__main__":
    if __package__:
        from .budget import guard
    else:
        from budget import guard
    guard()


import json
import re
import subprocess
import time
from tempfile import TemporaryDirectory
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import requests
from bs4 import BeautifulSoup

NARIKIRI = 'なりきり絵本'
PETIT = 'プチ童話館'
PEKERONPA = 'ペケロンパ'
HAIKU = 'はいく'
DRILL = '低学年の無料学習ドリル'
EHONNAVI = '絵本ナビ'

ROOTS = {
    NARIKIRI: 'https://www.narikiri-ehon.com/read/index.html',
    PETIT: 'https://petitdowa.net/',
    PEKERONPA: 'https://pekeronpa.com/',
    HAIKU: 'https://8iku.com/book/',
    DRILL: 'https://drill.es70.com/kokugo/teigakunenonndoku1.html',
    EHONNAVI: 'https://www.ehonnavi.net/browse_all/',
}
JAPANESE = re.compile(r'[ぁ-ゖァ-ヺ一-龯々]')
SENTENCE_END = re.compile(r'[。！？!?]+')
OUTPUT = Path(__file__).resolve().parents[1] / 'data' / 'raw'


class Crawl:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers['User-Agent'] = 'JapaneseReadingResearch/1.0'
        self.last_request = defaultdict(float)
        self.rows = []
        self.coverage = defaultdict(list)
        self.skips = []
        self.failures = []

    def skip(self, source, url, reason):
        self.skips.append(dict(source=source, url=url, reason=reason))

    def fetch(self, source, url):
        host = urlsplit(url).netloc
        elapsed = time.monotonic() - self.last_request[host]
        time.sleep(max(0, 0.5 - elapsed))
        try:
            response = self.session.get(url, timeout=20)
            response.raise_for_status()
        except requests.RequestException as error:
            self.failures.append(dict(source=source, url=url, reason=str(error)))
            return None
        finally:
            self.last_request[host] = time.monotonic()
        self.coverage[source].append(url)
        return response.content

    def html(self, source, url):
        data = self.fetch(source, url)
        if data is None:
            return None
        soup = BeautifulSoup(data, 'lxml')
        for ruby_annotation in soup.select('rt, rp'):
            ruby_annotation.decompose()
        return soup

    def pdf(self, source, url):
        data = self.fetch(source, url)
        if data is None:
            return None
        try:
            with TemporaryDirectory() as directory:
                path = Path(directory) / 'book.pdf'
                path.write_bytes(data)
                xml = subprocess.run(
                    ['pdftohtml', '-xml', '-i', '-stdout', str(path)],
                    check=True, capture_output=True,
                ).stdout
            return BeautifulSoup(xml, 'xml')
        except (OSError, subprocess.SubprocessError) as error:
            self.failures.append(dict(source=source, url=url, reason=str(error)))
            return None

    def add(self, source, url, title, paragraphs, level=None):
        text = '\n'.join(line.strip() for line in paragraphs if JAPANESE.search(line))
        if re.search(r'^[０01１][歳才]', title):
            self.skip(source, url, 'Target age is 0 or 1')
        elif len(SENTENCE_END.findall(text)) < 3:
            self.skip(source, url, 'Fewer than three sentences or no extractable text')
        else:
            row = dict(title=title, source=source, url=url, text=text)
            if level:
                row['levelHint'] = level
            self.rows.append(row)


def links(soup, base, path_pattern):
    if soup is None:
        return {}
    result = {}
    for anchor in soup.select('a[href]'):
        url = urljoin(base, anchor['href'])
        path = urlsplit(url).path
        if urlsplit(url).netloc == urlsplit(base).netloc and re.fullmatch(path_pattern, path):
            result.setdefault(url, anchor.get_text(' ', strip=True))
    return result


def block_text(node):
    for br in node.find_all('br'):
        br.replace_with('\n')
    return '\n'.join(line.strip() for line in node.get_text().splitlines() if line.strip())


def narikiri(crawl):
    root = ROOTS[NARIKIRI]
    for url, name in sorted(links(crawl.html(NARIKIRI, root), root, r'/read/\d+\.html').items()):
        page = crawl.html(NARIKIRI, url)
        if page is None:
            continue
        title = page.select_one('h2')
        name = re.split(r'\s+[文作]\s*[:：]', title.get_text(' ', strip=True))[0] if title else name
        text = [block_text(p).replace('\n', '') for p in page.select('.sentence_area p.vertical_text')]
        crawl.add(NARIKIRI, url, name, [p for p in text if not re.search(r'[文作絵]\s*[:：]', p)], '絵本')


def petit(crawl):
    for root in (ROOTS[PETIT], 'https://flowertales.net/', 'https://fableworld.net/'):
        index = crawl.html(PETIT, root)
        for url in (root, *links(index, root, r'/[\w-]+\.html')):
            page = index if url == root else crawl.html(PETIT, url)
            if page is None:
                continue
            title = page.select_one('.column_padding > h1, .column_padding > h3')
            if title is None:
                crawl.skip(PETIT, url, 'No story heading')
                continue
            name = re.sub(r'^第.+?話\s*', '', title.get_text(strip=True)).strip('「」')
            paragraphs = []
            for paragraph in title.parent.select(':scope > p'):
                plain = block_text(paragraph)
                if re.search(r'^(?:※|★|written by|[（(]?by\s|この物語の余韻)|おわり$|https?://', plain, re.I):
                    continue
                paragraphs.extend(plain.splitlines())
            crawl.add(PETIT, url, name, paragraphs)


def pekeronpa(crawl):
    root = ROOTS[PEKERONPA]
    for url in sorted(links(crawl.html(PEKERONPA, root), root, r'/detail/\d+\.html')):
        page = crawl.html(PEKERONPA, url)
        if page is None:
            continue
        title = page.select_one('.detail-heading')
        if title is None:
            crawl.skip(PEKERONPA, url, 'No story heading')
            continue
        paragraphs = [block_text(p) for p in page.select('.story-container .container-narrow p')]
        crawl.add(PEKERONPA, url, title.get_text(strip=True), paragraphs)


def haiku(crawl):
    root = ROOTS[HAIKU]
    catalog = [root]
    visited = set()
    for index in catalog:
        if index in visited:
            continue
        visited.add(index)
        page = crawl.html(HAIKU, index)
        catalog.extend(url for url in links(page, index, r'/book/page/\d+/') if url not in catalog)
        for url in links(page, index, r'/book/(?!page/)[\w-]+/'):
            detail = crawl.html(HAIKU, url)
            if detail is None:
                continue
            title = detail.select_one('h3')
            name = title.get_text(' ', strip=True) if title else detail.title.get_text(strip=True)
            pdf = next((a for a in detail.select('a[href]') if '印刷用PDF' in a.get_text(strip=True)), None)
            if pdf is None:
                crawl.skip(HAIKU, url, 'Image-based reader with no linked printable PDF')
                continue
            text = crawl.pdf(HAIKU, urljoin(url, pdf['href']))
            if text is None:
                continue
            fonts = pdf_fonts(text)
            paragraphs = []
            for part in text.select('page')[1:]:
                if re.search(r'発行[所元日]|無断転載|©|All rights reserved', part.get_text()):
                    break
                lines = list(pdf_story_lines(part))
                sizes = Counter()
                for node in lines:
                    sizes[fonts[node['font']]] += len(node.get_text(strip=True))
                if sizes:
                    body_size = sizes.most_common(1)[0][0]
                    paragraphs.extend(
                        node.get_text(strip=True) for node in lines
                        if fonts[node['font']] >= body_size * 0.7 and JAPANESE.search(node.get_text())
                    )
            if not paragraphs:
                crawl.skip(HAIKU, url, 'Image-only printable edition with no usable text layer')
                continue
            crawl.add(HAIKU, url, name, paragraphs)


def pdf_fonts(xml):
    return {font['id']: int(font['size']) for font in xml.select('fontspec')}


def pdf_story_lines(page):
    return (
        line for line in page.select('text[font]')
        if re.search(r'[ぁ-ゖァ-ヺ一-龯々、。！？「」『』…︐-︙﹁-﹈0-9０-９]', line.get_text())
    )


def drill(crawl):
    root = ROOTS[DRILL]
    for url in (root, urljoin(root, 'teigakunenondoku2.html')):
        page = crawl.html(DRILL, url)
        if page is None:
            continue
        stories = defaultdict(list)
        for anchor in page.select('a[href$=".pdf"]'):
            heading = anchor.find_previous(['h3', 'h4'])
            title = anchor.get_text(strip=True) or (heading.get_text(strip=True) if heading else '')
            if title:
                stories[title].append(urljoin(url, anchor['href']))
        for title, pdfs in stories.items():
            paragraphs = []
            for pdf in dict.fromkeys(pdfs):
                text = crawl.pdf(DRILL, pdf)
                if text is None:
                    continue
                fonts = pdf_fonts(text)
                fragments = []
                for part in text.select('page'):
                    for node in pdf_story_lines(part):
                        if fonts[node['font']] >= 18 and int(node['left']) < int(part['width']) * 0.82:
                            fragments.append(node.get_text(strip=True))
                paragraph = unicodedata.normalize('NFKC', ''.join(fragments))
                heading = re.escape(title) + r'(?:新美南吉|宮沢賢治)'
                paragraphs.append(re.sub(r'^' + heading, '', paragraph))
            if len(paragraphs) != len(set(pdfs)):
                crawl.skip(DRILL, pdfs[0], 'Incomplete worksheet sequence')
                continue
            crawl.add(DRILL, pdfs[0], title, paragraphs, '小学校低学年')


def main():
    crawl = Crawl()
    narikiri(crawl)
    petit(crawl)
    pekeronpa(crawl)
    haiku(crawl)
    drill(crawl)
    url = ROOTS[EHONNAVI]
    if crawl.html(EHONNAVI, url) is not None:
        crawl.skip(EHONNAVI, url, 'Full preview is a one-time app-only reader; public catalog contains book metadata')
    OUTPUT.mkdir(parents=True, exist_ok=True)
    report = dict(
        counts={source: Counter(row['source'] for row in crawl.rows)[source] for source in ROOTS},
        coverage=dict(crawl.coverage),
        skips=crawl.skips,
        failures=crawl.failures,
    )
    for filename, content in [('books.json', crawl.rows), ('books_report.json', report)]:
        (OUTPUT / filename).write_text(json.dumps(content, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
