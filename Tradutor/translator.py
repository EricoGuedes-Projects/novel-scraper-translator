"""Tradução via API da Anthropic: (1) glossário, (2) tradução capítulo a capítulo."""
from __future__ import annotations

import json
import re
from pathlib import Path

import anthropic

from Tradutor.glossary import Glossary, GlossaryUpdate
from Tradutor.prompts import GLOSSARY_SYSTEM, TRANSLATE_SYSTEM

DEFAULT_MODEL = "claude-opus-5-5"
FALLBACK_BETA = "server-side-fallback-2026-07-01"


def list_chapters(novel_dir: Path) -> list[Path]:
    return sorted((novel_dir / "capitulos").glob("*.txt"))


def chapter_number(p: Path) -> int:
    return int(p.stem)


class Translator:
    def __init__(self, raw_dir: Path, out_root: Path, target: str = "português do Brasil",
                 model: str = DEFAULT_MODEL, effort: str = "medium", use_fallback: bool = True):
        self.raw_dir = raw_dir
        self.target = target
        self.model = model
        self.effort = effort
        self.use_fallback = use_fallback
        # Output/raw/<idioma>/<site>/<obra>  ->  Output/translated/<idioma>/<site>/<obra>
        rel = raw_dir.resolve().relative_to((out_root / "raw").resolve())
        self.out_dir = out_root / "translated" / rel
        self.client = anthropic.Anthropic()  # ANTHROPIC_API_KEY ou `ant auth login`
        self.glossary = Glossary(self.out_dir / "glossario.json")

    # ------------------------------------------------------------------ etapa 1
    def build_glossary(self, batch_chars: int = 150_000, start: int = 1, end: int | None = None):
        files = [p for p in list_chapters(self.raw_dir)
                 if chapter_number(p) >= start and (end is None or chapter_number(p) <= end)
                 and chapter_number(p) > self.glossary.last_chapter]
        if not files:
            print("Glossário já cobre todos os capítulos selecionados.")
            return
        batches, cur, size = [], [], 0
        for p in files:  # agrupa capítulos até o limite de caracteres (1 chamada se couber tudo)
            n = len(p.read_text("utf-8"))
            if cur and size + n > batch_chars:
                batches.append(cur)
                cur, size = [], 0
            cur.append(p)
            size += n
        batches.append(cur)

        for i, batch in enumerate(batches, 1):
            text = "\n\n".join(f"=== CAPÍTULO {chapter_number(p)} ===\n{p.read_text('utf-8')}"
                               for p in batch)
            user = (f"# GLOSSÁRIO ATUAL\n{self.glossary.as_prompt()}\n\n"
                    f"# TRECHO DA HISTÓRIA (capítulos {chapter_number(batch[0])}-"
                    f"{chapter_number(batch[-1])})\n{text}")
            print(f"Glossário: lote {i}/{len(batches)} "
                  f"(caps {chapter_number(batch[0])}-{chapter_number(batch[-1])})...")
            resp = self.client.messages.parse(
                model=self.model, max_tokens=16000,
                system=GLOSSARY_SYSTEM.format(target=self.target),
                messages=[{"role": "user", "content": user}],
                output_config={"effort": self.effort},
                output_format=GlossaryUpdate,
            )
            self._check(resp)
            added = self.glossary.merge(resp.parsed_output)
            self.glossary.last_chapter = chapter_number(batch[-1])
            self.glossary.save()
            print(f"  {added} entradas novas/atualizadas (total {len(self.glossary.entries)})")

    # ------------------------------------------------------------------ etapa 2
    def translate_all(self, start: int = 1, end: int | None = None, overwrite: bool = False):
        out_chapters = self.out_dir / "capitulos"
        out_chapters.mkdir(parents=True, exist_ok=True)
        meta = self.raw_dir / "meta.json"
        if meta.exists():
            (self.out_dir / "meta.json").write_text(meta.read_text("utf-8"), "utf-8")

        files = list_chapters(self.raw_dir)
        for idx, p in enumerate(files):
            n = chapter_number(p)
            if n < start or (end is not None and n > end):
                continue
            dest = out_chapters / p.name
            if dest.exists() and not overwrite:
                print(f"[{n:04d}] já traduzido, pulando")
                continue
            prev_orig = prev_tr = None
            if idx > 0:
                prev_dest = out_chapters / files[idx - 1].name
                if prev_dest.exists():
                    prev_orig = files[idx - 1].read_text("utf-8")
                    prev_tr = prev_dest.read_text("utf-8")
            print(f"[{n:04d}] traduzindo...")
            dest.write_text(self._translate_chapter(p.read_text("utf-8"), prev_orig, prev_tr),
                            encoding="utf-8")

    def _translate_chapter(self, text: str, prev_orig: str | None, prev_tr: str | None) -> str:
        system = [{
            "type": "text",
            "text": TRANSLATE_SYSTEM.format(target=self.target, glossary=self.glossary.as_prompt()),
            "cache_control": {"type": "ephemeral"},  # glossário igual em todos os capítulos
        }]
        parts = []
        if prev_orig and prev_tr:
            parts.append("# CAPÍTULO ANTERIOR (somente contexto)\n## Original\n"
                         f"{prev_orig}\n\n## Tradução\n{prev_tr}\n")
        parts.append(f"# CAPÍTULO A TRADUZIR\n{text}")
        kwargs = dict(model=self.model, max_tokens=64000, system=system,
                      messages=[{"role": "user", "content": "\n".join(parts)}],
                      output_config={"effort": self.effort})
        if self.use_fallback:  # se o modelo recusar, a API refaz a chamada em outro modelo
            stream_cm = self.client.beta.messages.stream(
                betas=[FALLBACK_BETA], fallbacks="default", **kwargs)
        else:
            stream_cm = self.client.messages.stream(**kwargs)
        with stream_cm as stream:
            msg = stream.get_final_message()
        self._check(msg)
        out = "".join(b.text for b in msg.content if b.type == "text").strip()
        if not out:
            raise RuntimeError("A resposta veio sem texto.")
        return out + "\n"

    @staticmethod
    def _check(msg) -> None:
        if msg.stop_reason == "refusal":
            cat = getattr(getattr(msg, "stop_details", None), "category", None)
            raise RuntimeError(f"Recusado pelo modelo (categoria: {cat}).")
        if msg.stop_reason == "max_tokens":
            raise RuntimeError("Resposta cortada por max_tokens.")
