"""Formato do Syosetu (ncode.syosetu.com) - Shōsetsuka ni Narō."""
from __future__ import annotations

import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from WebScrapper.base import Chapter, SiteFormat

URL_RE = re.compile(r"https?://ncode\.syosetu\.com/(n\w+)/(?:(\d+)/?)?")


class SyosetuFormat(SiteFormat):
    site = "syosetu"
    language = "japones"
    hosts = ("syosetu.com",)
    cookies = [
        {"name": "over18", "value": "yes", "domain": ".syosetu.com", "path": "/"},
    ]
    wait_selector = ".p-novel__text, .p-eplist"

    def novel_id(self, url: str) -> str:
        m = URL_RE.match(url)
        if not m:
            raise ValueError(f"URL do Syosetu inesperada: {url}")
        return m.group(1)

    def is_chapter_url(self, url: str) -> bool:
        m = URL_RE.match(url)
        return bool(m and m.group(2))

    def first_chapter_url(self, index_html: str, url: str) -> str | None:
        soup = BeautifulSoup(index_html, "lxml")
        a = soup.select_one("a.p-eplist__subtitle") or soup.select_one(".p-eplist a[href]")
        return urljoin(url, a["href"]) if a else None

    def parse_novel_title(self, html: str) -> str:
        soup = BeautifulSoup(html, "lxml")
        h1 = soup.select_one("h1.p-novel__title:not(.p-novel__title--rensai)")
        if h1:
            return h1.get_text(strip=True)
        # página de capítulo: <title>『Título』-Subtítulo - Capítulo</title>
        title = soup.title.get_text() if soup.title else ""
        m = re.match(r"『(.+?)』", title)
        return m.group(1) if m else title.strip()

    def parse_chapter(self, html: str, url: str) -> Chapter:
        soup = BeautifulSoup(html, "lxml")
        m = URL_RE.match(url)
        number = int(m.group(2)) if m and m.group(2) else 1

        title_el = soup.select_one("h1.p-novel__title")
        title = title_el.get_text(strip=True) if title_el else f"Capítulo {number}"

        # Corpo principal: ignora prefácio (--preface) e posfácio (--afterword) do autor.
        body = None
        for div in soup.select("div.js-novel-text.p-novel__text"):
            cls = div.get("class", [])
            if "p-novel__text--preface" in cls or "p-novel__text--afterword" in cls:
                continue
            body = div
            break
        if body is None:
            raise ValueError(f"Corpo do capítulo não encontrado em {url}")

        # Furigana: mantém a leitura como 漢字《かな》 (ajuda a romanizar nomes).
        for ruby in body.find_all("ruby"):
            rt = ruby.find("rt")
            reading = rt.get_text(strip=True) if rt else ""
            for t in ruby.find_all(["rt", "rp"]):
                t.decompose()
            if reading:
                ruby.append(f"《{reading}》")

        lines = [p.get_text().strip() for p in body.find_all("p")]
        text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()

        nxt = soup.select_one("a.c-pager__item--next")
        next_url = urljoin(url, nxt["href"]) if nxt and nxt.get("href") else None
        return Chapter(number=number, title=title, text=text, next_url=next_url)
