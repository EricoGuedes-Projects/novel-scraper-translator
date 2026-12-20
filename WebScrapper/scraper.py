"""Web scraper: Playwright baixa o HTML, o formato do site extrai o conteúdo."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

from WebScrapper.base import SiteFormat, find_format

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


def novel_folder_name(title: str, novel_id: str) -> str:
    """Abreviação do título (iniciais, se for alfabeto latino) + id da obra."""
    words = re.findall(r"[A-Za-z0-9]+", title)
    only_latin = bool(words) and all(ord(c) < 128 for c in title)
    if only_latin:
        abbr = "".join(w[0].upper() for w in words[:8]) if len(words) > 1 else words[0][:12]
    else:
        abbr = ""
    return f"{abbr}_{novel_id}" if abbr else novel_id


def chapter_filename(number: int) -> str:
    return f"{number:04d}.txt"


def scrape(url: str, out_root: Path, max_chapters: int | None = None,
           delay: float = 1.5, headed: bool = False) -> Path:
    fmt: SiteFormat = find_format(url)
    novel_id = fmt.novel_id(url)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=not headed)
        ctx = browser.new_context(user_agent=USER_AGENT)
        if fmt.cookies:
            ctx.add_cookies(fmt.cookies)
        page = ctx.new_page()

        def fetch(u: str, attempts: int = 5) -> str:
            for i in range(1, attempts + 1):
                try:
                    page.goto(u, wait_until="domcontentloaded", timeout=60_000)
                    if fmt.wait_selector:
                        page.wait_for_selector(fmt.wait_selector, timeout=30_000)
                    return page.content()
                except PlaywrightError as e:
                    if i == attempts:
                        raise
                    wait = 5 * i
                    print(f"  falha ao abrir {u} ({str(e).splitlines()[0]}); "
                          f"tentativa {i}/{attempts}, aguardando {wait}s")
                    time.sleep(wait)

        html = fetch(url)
        if fmt.is_chapter_url(url):
            first_url = url
        else:  # URL do índice: descobre o capítulo 1
            first_url = fmt.first_chapter_url(html, url)
            if not first_url:
                raise SystemExit("Não foi possível achar o primeiro capítulo no índice.")
            html = fetch(first_url)

        novel_title = fmt.parse_novel_title(html)
        novel_dir = (out_root / "raw" / fmt.language / fmt.site
                     / novel_folder_name(novel_title, novel_id))
        chap_dir = novel_dir / "capitulos"
        chap_dir.mkdir(parents=True, exist_ok=True)

        meta_path = novel_dir / "meta.json"
        meta = json.loads(meta_path.read_text("utf-8")) if meta_path.exists() else {}
        meta.update(novel_title=novel_title, novel_id=novel_id, site=fmt.site,
                    language=fmt.language, source_url=url)
        meta.setdefault("chapters", {})
        print(f"Obra: {novel_title}\nPasta: {novel_dir}")

        current, page_html, count = first_url, html, 0
        while current:
            chapters = meta["chapters"]
            known = next((k for k, v in chapters.items() if v["url"] == current), None)
            if known and (chap_dir / chapter_filename(int(known))).exists():
                # já baixado: segue o link salvo, sem novo acesso
                print(f"[{int(known):04d}] já existe, pulando")
                current, page_html = chapters[known].get("next_url"), None
                continue

            if max_chapters is not None and count >= max_chapters:
                break
            if page_html is None:
                time.sleep(delay)
                page_html = fetch(current)
            ch = fmt.parse_chapter(page_html, current)
            (chap_dir / chapter_filename(ch.number)).write_text(
                f"{ch.title}\n\n{ch.text}\n", encoding="utf-8")
            chapters[str(ch.number)] = {"title": ch.title, "url": current,
                                        "next_url": ch.next_url}
            meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), "utf-8")
            count += 1
            print(f"[{ch.number:04d}] {ch.title}")
            current, page_html = ch.next_url, None
        browser.close()
    return novel_dir
