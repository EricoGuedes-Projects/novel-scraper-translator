"""Glossário de nomes (personagens, lugares, itens...) para manter a tradução consistente."""
from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, Field


class GlossaryEntry(BaseModel):
    original: str = Field(description="Termo exatamente como aparece no texto original")
    translation: str = Field(description="Tradução/romanização escolhida (definitiva)")
    category: str = Field(description="character | place | organization | item | skill | title | term")
    gender: str = Field(description="Só para personagens: masculino | feminino | outro | desconhecido. Vazio nos demais")
    rank_or_position: str = Field(description="Posto, título nobiliárquico, cargo, classe ou função (ex.: 'Conde', 'Capitão'). Vazio se não houver")
    notes: str = Field(description="Observações curtas: relação com outros personagens, forma de tratamento, leitura do furigana etc.")


class GlossaryUpdate(BaseModel):
    entries: list[GlossaryEntry] = Field(
        description="Somente entradas NOVAS ou que precisam ser CORRIGIDAS/COMPLETADAS (mesmo 'original')")


class Glossary:
    def __init__(self, path: Path):
        self.path = path
        self.entries: dict[str, dict] = {}
        self.last_chapter: int = 0  # último capítulo já analisado na extração
        if path.exists():
            data = json.loads(path.read_text("utf-8"))
            self.entries = {e["original"]: e for e in data.get("entries", [])}
            self.last_chapter = data.get("last_chapter", 0)

    def merge(self, update: GlossaryUpdate) -> int:
        for e in update.entries:
            d = e.model_dump()
            old = self.entries.get(d["original"], {})
            # não apaga informação já conhecida com campo vazio
            for k, v in old.items():
                if not d.get(k):
                    d[k] = v
            self.entries[d["original"]] = d
        return len(update.entries)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {"last_chapter": self.last_chapter,
                "entries": sorted(self.entries.values(), key=lambda e: (e["category"], e["original"]))}
        self.path.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")

    def as_prompt(self) -> str:
        """Versão compacta para enviar ao modelo."""
        lines = []
        for e in sorted(self.entries.values(), key=lambda e: (e["category"], e["original"])):
            extra = " | ".join(x for x in (
                e.get("gender"), e.get("rank_or_position"), e.get("notes")) if x)
            lines.append(f'- [{e["category"]}] {e["original"]} => {e["translation"]}'
                         + (f" ({extra})" if extra else ""))
        return "\n".join(lines) if lines else "(vazio)"
