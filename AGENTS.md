# CalÃ­ope: notes for developers and AI helpers

CalÃ­ope is a local roleplay / tabletop RPG app. One FastAPI server (`backend/app/main.py`) serves the API and the
built React interface (`frontend/dist`). The AI is either LM Studio or the built-in llama.cpp engine (`runtime.py`).
Single user, localhost only, no login. The owner does not program: changes must keep `Play.bat` one-click.

## Names used in the interface
- **CalÃ­ope**: the app (files and the exe use `Caliope`, without the accent).
- **the Aedo**: the game master (the code still says GM / `gm_world`, `gm_cast`).
- **Cantos**: chapters of a story. **the Muse**: the writing helper.

## Layout
- `backend/app/`: `engine.py` runs a turn (prompt, stream, tracker, memories); `prompts.py` builds the prompt
  (stable system prefix first, volatile `[GM notes]` attached to the newest user message, so the model's cache is reused);
  `conversations.py` + `db.py` are the SQLite store (snapshots for undo are zlib-compressed in `messages.snapshot`);
  `services.py` wires everything. Game systems done by code, not the AI: `combat.py`, `worldtime.py` (calendar),
  `resources.py`, `shop.py`, `checks.py`, `statusbook.py` (INFO block), `signals.py` (skip the tracker on quiet turns).
- `backend/tests/`: `python -m unittest discover -s tests -t .` from `backend/`. `tests/test_api_smoke.py` imports `main.py`
  and calls endpoints straight through ASGI (no network); it runs wherever FastAPI is installed and is skipped elsewhere. A fake model is used; no GPU, network
  or LM Studio needed. `make_services()` in `tests/test_core.py` gives a fresh in-memory app.
- `frontend/src/`: React (no router, no state library). API calls only in `api.js`. Help texts for `?` tips in `helpTexts.js`.
- `backend/launcher.py` (Play.bat), `backend/desktop.py` + `build_exe.py` (Caliope.exe), `assets/` (icon).

## Rules that keep the app working
- Prefer code over the AI for anything countable (dice, money, HP, time, resources). The 8B model only narrates.
- Turns that change the state before the message (combat, trade, ability, rest, time skip) store a snapshot on the
  user message; undo, rewind and re-send restore it.
- Never send names or player text to online picture services; never send anything online without a setting the user turned on.
- Keep `local_only` (Host/Origin check) in `main.py`. Never `eval`/`exec` text from cards, Library files or the model
  (`dnd5e/levels._formula` shows a safe arithmetic reader). Uploads have size limits (`UPLOAD_LIMITS`).
- New settings: add to `DEFAULT_SETTINGS` in `config.py` (validate in `_coerce`), a help text, and a Settings row.
- Each feature: its own branch, tests, a README section, then a version tag (`v2.x.0`).
- Interface text is written in English in the components. Every new visible text (labels, buttons, tooltips,
  placeholders, help texts, backend error messages) also gets its PortuguÃªs (Brasil) line in
  `frontend/src/i18n/pt-BR.json` ("exact", or "patterns" with {0}, {1}â€¦ for names and numbers). The watcher in
  `i18n/index.js` swaps them on screen; story text (`.bubble`) and anything typed are never translated. Mark other
  user content with the `no-tr` class.
- `frontend/src/dialogs.jsx`: use `await ask.confirm/prompt/alert`, never the browser's `window.confirm/prompt/alert`.

## Etapa 1 â€” Mood DeterminÃ­stico Antes do Tracker (ConcluÃ­da)
- **Arquivos alterados:** `backend/app/engine.py`, `backend/app/prompts.py`, `backend/tests/test_core.py`, `backend/tests/test_jukebox.py` (artefato temporÃ¡rio `fix_prompts.py` removido).
- **Comportamento:** Quando o tracker vai analisar uma troca, `guess_mood(reply)` Ã© executado antes de `_analyze()`. Se retornar um humor vÃ¡lido, `state["scene_mood"]` Ã© atualizado (quando diferente do atual) e `mood_known=True` omite `scene_mood` da instruÃ§Ã£o e do JSON schema do tracker; se nÃ£o detectar, o tracker preenche `scene_mood` normalmente.
- **Premissas e riscos:** `guess_mood(reply)` depende de correspondÃªncia de palavras-chave na resposta; `ANALYSIS_SCHEMA` e `ANALYSIS_SCHEMA_LITE` nÃ£o sÃ£o mutados diretamente (cÃ³pia local em `analysis_schema`).
- **Testes:** Executados via `.\.venv\Scripts\python.exe -m unittest tests/test_jukebox.py tests/test_signals.py` a partir de `backend/` (`Ran 11 tests ... OK`). ExecuÃ§Ã£o anterior interrompida por limite de cota de modelo de terceiros no Antigravity.
- **PrÃ³ximo passo:** Commitar a Etapa 1 e seguir para a Etapa 2 (`LENGTH_HINTS` em `backend/app/prompts.py`).

## Etapa 1 — Mood Determinístico Antes do Tracker (Concluída — v2.50.3)
- **Arquivos alterados:** backend/app/engine.py, backend/app/prompts.py, backend/tests/test_core.py, backend/tests/test_jukebox.py (artefato temporário fix_prompts.py removido).
- **Comportamento:** Quando o tracker vai analisar uma troca, guess_mood(reply) é executado antes de _analyze(). Se retornar um humor válido, state["scene_mood"] é atualizado (quando diferente do atual) e mood_known=True omite scene_mood da instrução e do JSON schema do tracker; se não detectar, o tracker preenche scene_mood normalmente.
- **Premissas e riscos:** guess_mood(reply) depende de correspondência de palavras-chave na resposta; ANALYSIS_SCHEMA e ANALYSIS_SCHEMA_LITE não são mutados diretamente (cópia local em analysis_schema).
- **Testes:** Executados via .\.venv\Scripts\python.exe -m unittest tests/test_jukebox.py tests/test_signals.py a partir de backend/ (Ran 11 tests ... OK).
- **Release / Tag:** v2.50.3
- **Próximo passo:** Seguir para a Etapa 2 (LENGTH_HINTS em backend/app/prompts.py).

## Etapa 2 — Compressão de LENGTH_HINTS (Concluída — v2.50.4)
- **Arquivos alterados:** backend/app/prompts.py, backend/tests/test_core.py.
- **Comportamento:** Comprime as descrições em LENGTH_HINTS ("short", "medium", "long") mantendo as faixas de parágrafos/palavras e o fechamento da última frase para economizar tokens nos prompts de sistema, atualizando a asserção correspondente em test_core.py.
- **Premissas e riscos:** Mantém LENGTH_TOKENS inalterado; o texto condensado pressupõe compreensão normal do modelo para abreviações como "~80-120 words".
- **Testes:** Executados via .\.venv\Scripts\python.exe -m unittest tests/test_jukebox.py tests/test_signals.py tests/test_core.py a partir de backend/ (Ran 68 tests ... OK).
- **Release / Tag:** v2.50.4
- **Próximo passo:** Seguir para a próxima etapa planejada da refatoração.

## Etapa 3 — Alinhamento de Tamanho de Resposta e Deduplicação no Tracker (Concluída — v2.50.5)
- **Arquivos alterados:** backend/app/prompts.py, backend/app/engine.py, backend/tests/test_core.py.
- **Comportamento:** Remove a diretriz conflitante "usually 1-4 paragraphs" de CORE_RULES para que a instrução de reply_length (LENGTH_HINTS) comande o tamanho da resposta, reaproveita o dicionário st já carregado antes de _analyze() e usa bool(res_line) na chamada de analysis_schema().
- **Premissas e riscos:** Mantém LENGTH_TOKENS e LENGTH_HINTS intactos; o limite final de tokens continua restrito por reply_token_limit() e max_tokens.
- **Testes:** Executados via .\.venv\Scripts\python.exe -m unittest tests/test_jukebox.py tests/test_signals.py tests/test_core.py a partir de backend/ (Ran 68 tests ... OK).
- **Release / Tag:** v2.50.5
- **Próximo passo:** Avaliar em cenários reais da Calíope e identificar novas otimizações caso necessário.

## Etapa 4 — Compressão do Prompt e Truncagem do Tracker (Concluída — v2.50.6)
- **Arquivos alterados:** backend/app/prompts.py, backend/tests/test_core.py.
- **Comportamento:** Condensa as instruções de new_npcs, character_notes, memories e regras de eventos reais em analysis_messages() e reduz o limite de truncagem de reply no tracker de 2500 para 1500 caracteres, adicionando validação em test_core.py.
- **Premissas e riscos:** Mantém o esquema JSON e os campos esperados pelo normalizador; respostas longas do GM com mudanças no final podem ser cortadas antes dos 1500 caracteres.
- **Testes:** Executados via .\.venv\Scripts\python.exe -m unittest tests/test_jukebox.py tests/test_signals.py tests/test_core.py a partir de backend/ (Ran 68 tests ... OK).
- **Release / Tag:** v2.50.6
- **Próximo passo:** Avaliar em uso real e avançar para filtros determinísticos adicionais em Python caso necessário.

## Etapa 5 — Filtro Determinístico de Entidades e Reúso de Estado no Tracker (Concluída — v2.50.7)
- **Arquivos alterados:** backend/app/engine.py, backend/tests/test_core.py.
- **Comportamento:** Filtra determinísticamente new_npcs e new_locations já conhecidos (incluindo nome do jogador, localização atual e duplicatas dentro do mesmo turno) em memória antes de persistir no repositório, além de reutilizar state e npcs já carregados em send() ao chamar _analyze().
- **Premissas e riscos:** Mantém find_npc() como guarda final no repositório e preserva a normalização de nomes existente em normalize_updates().
- **Testes:** Executados via .\.venv\Scripts\python.exe -m unittest tests/test_jukebox.py tests/test_signals.py tests/test_core.py a partir de backend/ (Ran 68 tests ... OK).
- **Release / Tag:** v2.50.7
- **Próximo passo:** Avaliar em uso real e verificar novos pontos de triagem determinística (como eventos/calendário ou memórias repetidas) se necessário.
