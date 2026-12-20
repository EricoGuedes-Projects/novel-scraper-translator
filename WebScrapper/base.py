"""Contrato dos formatos de site e registro automático.

Para suportar um novo site, crie um arquivo `WebScrapper/formats/<nome>_format.py`
com uma subclasse de `SiteFormat`. Ela é descoberta automaticamente.
"""
from __future__ import annotations

import importlib
import pkgutil
from dataclasses import dataclass
from urllib.parse import urlparse

REGISTRY: list["SiteFormat"] = []


@dataclass
class Chapter:
    number: int
    title: str
    text: str
    next_url: str | None = None


class SiteFormat:
    # --- a preencher em cada formato ---
    site: str = ""            # nome da pasta do site (ex.: "syosetu")
    language: str = ""        # idioma do texto original (ex.: "japones")
    hosts: tuple[str, ...] = ()
    cookies: list[dict] = []  # cookies a injetar (ex.: confirmação de maioridade)
    wait_selector: str | None = None  # seletor CSS aguardado antes de copiar o HTML

    def __init_subclass__(cls, **kw):
        super().__init_subclass__(**kw)
        if cls.site:
            REGISTRY.append(cls())

    def matches(self, url: str) -> bool:
        host = urlparse(url).netloc.lower()
        return any(host == h or host.endswith("." + h) for h in self.hosts)

    # --- métodos que cada formato implementa ---
    def novel_id(self, url: str) -> str:
        raise NotImplementedError

    def is_chapter_url(self, url: str) -> bool:
        raise NotImplementedError

    def first_chapter_url(self, index_html: str, url: str) -> str | None:
        """Dada a página de índice da obra, devolve a URL do capítulo 1."""
        raise NotImplementedError

    def parse_novel_title(self, html: str) -> str:
        raise NotImplementedError

    def parse_chapter(self, html: str, url: str) -> Chapter:
        raise NotImplementedError


def load_formats() -> list[SiteFormat]:
    """Importa todos os módulos *_format.py da pasta formats/."""
    from WebScrapper import formats

    for mod in pkgutil.iter_modules(formats.__path__):
        if mod.name.endswith("_format"):
            importlib.import_module(f"WebScrapper.formats.{mod.name}")
    return REGISTRY


def find_format(url: str) -> SiteFormat:
    for fmt in load_formats():
        if fmt.matches(url):
            return fmt
    known = ", ".join(sorted({f.site for f in REGISTRY})) or "nenhum"
    raise SystemExit(f"Nenhum formato cadastrado para {url}. Formatos disponíveis: {known}")
