"""CLI do App Tradutor.

  python main.py scrape <url> [--max-chapters N]
  python main.py translate <pasta da obra em Output/raw/...> [--glossary-only | --skip-glossary]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "Output"


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Scraper + tradutor de novels")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("scrape", help="baixa os capítulos de uma obra")
    s.add_argument("url", help="URL de um capítulo ou do índice da obra")
    s.add_argument("--max-chapters", type=int, help="limite de capítulos novos a baixar")
    s.add_argument("--delay", type=float, default=1.5, help="segundos entre páginas")
    s.add_argument("--headed", action="store_true", help="mostra o navegador")

    t = sub.add_parser("translate", help="gera glossário e traduz os capítulos")
    t.add_argument("novel_dir", help="pasta da obra, ex.: Output/raw/japones/syosetu/CNP_n3014fi")
    t.add_argument("--target", default="português do Brasil")
    t.add_argument("--model", default="claude-opus-5-5")
    t.add_argument("--effort", default="medium", choices=["low", "medium", "high", "xhigh", "max"])
    t.add_argument("--from", dest="start", type=int, default=1, help="capítulo inicial")
    t.add_argument("--to", dest="end", type=int, help="capítulo final")
    t.add_argument("--glossary-only", action="store_true", help="só gera o glossário")
    t.add_argument("--skip-glossary", action="store_true", help="só traduz, usando o glossário existente")
    t.add_argument("--glossary-batch-chars", type=int, default=150_000,
                   help="tamanho máximo (caracteres) de cada chamada de glossário")
    t.add_argument("--overwrite", action="store_true", help="retraduz capítulos já feitos")
    t.add_argument("--no-fallback", action="store_true", help="desliga o fallback em caso de recusa")

    a = ap.parse_args()
    if a.cmd == "scrape":
        from WebScrapper.scraper import scrape
        scrape(a.url, OUTPUT, a.max_chapters, a.delay, a.headed)
    else:
        from Tradutor.translator import Translator
        tr = Translator(Path(a.novel_dir), OUTPUT, a.target, a.model, a.effort, not a.no_fallback)
        if not a.skip_glossary:
            tr.build_glossary(a.glossary_batch_chars, a.start, a.end)
        if not a.glossary_only:
            tr.translate_all(a.start, a.end, a.overwrite)


if __name__ == "__main__":
    main()
