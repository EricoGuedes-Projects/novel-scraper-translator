# App Tradutor

App local (sem servidor) em duas partes: **WebScrapper** (baixa novels) e **Tradutor** (glossário + tradução via Claude).

## Instalação
```
pip install -r requirements.txt
python -m playwright install chromium
set ANTHROPIC_API_KEY=sk-ant-...      # só para o tradutor
```
> Windows: se o `pip install anthropic` falhar com "No such file or directory", ative caminhos longos
> (`LongPathsEnabled`) ou use um venv em caminho curto (ex.: `python -m venv C:\tv`).

## Estrutura
```
main.py                      CLI
WebScrapper/
  base.py                    contrato SiteFormat + descoberta automática de formatos
  scraper.py                 Playwright + loop de capítulos (retomável)
  formats/syosetu_format.py  formato do Syosetu (um arquivo por site: *_format.py)
Tradutor/
  glossary.py  prompts.py  translator.py
Output/
  raw/<idioma>/<site>/<obra>/capitulos/0001.txt ...  + meta.json
  translated/<idioma>/<site>/<obra>/capitulos/...   + glossario.json
```

## Uso
```
python main.py scrape https://ncode.syosetu.com/n3014fi/1/            # tudo
python main.py scrape https://ncode.syosetu.com/n3014fi/ --max-chapters 10
python main.py translate Output/raw/japones/syosetu/CNP_n3014fi
python main.py translate Output/raw/japones/syosetu/CNP_n3014fi --glossary-only   # revise o glossario.json
python main.py translate Output/raw/japones/syosetu/CNP_n3014fi --skip-glossary --from 1 --to 20
```
Ambos os comandos retomam de onde pararam (capítulos já baixados/traduzidos são pulados).

## Novo site
Crie `WebScrapper/formats/<nome>_format.py` com uma subclasse de `SiteFormat` (`site`, `language`,
`hosts`, `novel_id`, `is_chapter_url`, `first_chapter_url`, `parse_novel_title`, `parse_chapter`).
Veja `syosetu_format.py`. Nenhuma outra alteração é necessária.

## Tradução
1. **Glossário**: a obra é lida em lotes (~150 mil caracteres; uma única chamada se couber tudo). Cada lote
   recebe o glossário acumulado e devolve só entradas novas/corrigidas: tradução, categoria, gênero e
   posição/título dos personagens. Fica em `glossario.json` e pode ser editado à mão antes da etapa 2.
2. **Tradução**: capítulo a capítulo, com glossário (em cache de prompt) + capítulo anterior (original e tradução).

Padrões: modelo `claude-opus-5-5` (`--model` troca), esforço `medium`, destino pt-BR (`--target`).
