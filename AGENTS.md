# Calíope: notes for developers and AI helpers

Calíope is a local roleplay / tabletop RPG app. One FastAPI server (`backend/app/main.py`) serves the API and the
built React interface (`frontend/dist`). The AI is either LM Studio or the built-in llama.cpp engine (`runtime.py`).
Single user, localhost only, no login. The owner does not program: changes must keep `Play.bat` one-click.

## Names used in the interface
- **Calíope**: the app (files and the exe use `Caliope`, without the accent).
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
  placeholders, help texts, backend error messages) also gets its Português (Brasil) line in
  `frontend/src/i18n/pt-BR.json` ("exact", or "patterns" with {0}, {1}… for names and numbers). The watcher in
  `i18n/index.js` swaps them on screen; story text (`.bubble`) and anything typed are never translated. Mark other
  user content with the `no-tr` class.
- `frontend/src/dialogs.jsx`: use `await ask.confirm/prompt/alert`, never the browser's `window.confirm/prompt/alert`.

## Etapa 1 — Mood Determinístico Antes do Tracker (Concluída)
- **Arquivos alterados:** `backend/app/engine.py`, `backend/app/prompts.py`, `backend/tests/test_core.py`, `backend/tests/test_jukebox.py` (artefato temporário `fix_prompts.py` removido).
- **Comportamento:** Quando o tracker vai analisar uma troca, `guess_mood(reply)` é executado antes de `_analyze()`. Se retornar um humor válido, `state["scene_mood"]` é atualizado (quando diferente do atual) e `mood_known=True` omite `scene_mood` da instrução e do JSON schema do tracker; se não detectar, o tracker preenche `scene_mood` normalmente.
- **Premissas e riscos:** `guess_mood(reply)` depende de correspondência de palavras-chave na resposta; `ANALYSIS_SCHEMA` e `ANALYSIS_SCHEMA_LITE` não são mutados diretamente (cópia local em `analysis_schema`).
- **Testes:** Executados via `.\.venv\Scripts\python.exe -m unittest tests/test_jukebox.py tests/test_signals.py` a partir de `backend/` (`Ran 11 tests ... OK`). Execução anterior interrompida por limite de cota de modelo de terceiros no Antigravity.
- **Próximo passo:** Commitar a Etapa 1 e seguir para a Etapa 2 (`LENGTH_HINTS` em `backend/app/prompts.py`).

## Etapa 1 � Mood Determin�stico Antes do Tracker (Conclu�da � v2.50.3)
- **Arquivos alterados:** backend/app/engine.py, backend/app/prompts.py, backend/tests/test_core.py, backend/tests/test_jukebox.py (artefato tempor�rio fix_prompts.py removido).
- **Comportamento:** Quando o tracker vai analisar uma troca, guess_mood(reply) � executado antes de _analyze(). Se retornar um humor v�lido, state["scene_mood"] � atualizado (quando diferente do atual) e mood_known=True omite scene_mood da instru��o e do JSON schema do tracker; se n�o detectar, o tracker preenche scene_mood normalmente.
- **Premissas e riscos:** guess_mood(reply) depende de correspond�ncia de palavras-chave na resposta; ANALYSIS_SCHEMA e ANALYSIS_SCHEMA_LITE n�o s�o mutados diretamente (c�pia local em analysis_schema).
- **Testes:** Executados via .\.venv\Scripts\python.exe -m unittest tests/test_jukebox.py tests/test_signals.py a partir de backend/ (Ran 11 tests ... OK).
- **Release / Tag:** v2.50.3
- **Pr�ximo passo:** Seguir para a Etapa 2 (LENGTH_HINTS em backend/app/prompts.py).

## Etapa 2 � Compress�o de LENGTH_HINTS (Conclu�da � v2.50.4)
- **Arquivos alterados:** backend/app/prompts.py, backend/tests/test_core.py.
- **Comportamento:** Comprime as descri��es em LENGTH_HINTS ("short", "medium", "long") mantendo as faixas de par�grafos/palavras e o fechamento da �ltima frase para economizar tokens nos prompts de sistema, atualizando a asser��o correspondente em test_core.py.
- **Premissas e riscos:** Mant�m LENGTH_TOKENS inalterado; o texto condensado pressup�e compreens�o normal do modelo para abrevia��es como "~80-120 words".
- **Testes:** Executados via .\.venv\Scripts\python.exe -m unittest tests/test_jukebox.py tests/test_signals.py tests/test_core.py a partir de backend/ (Ran 68 tests ... OK).
- **Release / Tag:** v2.50.4
- **Pr�ximo passo:** Seguir para a pr�xima etapa planejada da refatora��o.

## Etapa 3 � Alinhamento de Tamanho de Resposta e Deduplica��o no Tracker (Conclu�da � v2.50.5)
- **Arquivos alterados:** backend/app/prompts.py, backend/app/engine.py, backend/tests/test_core.py.
- **Comportamento:** Remove a diretriz conflitante "usually 1-4 paragraphs" de CORE_RULES para que a instru��o de reply_length (LENGTH_HINTS) comande o tamanho da resposta, reaproveita o dicion�rio st j� carregado antes de _analyze() e usa bool(res_line) na chamada de analysis_schema().
- **Premissas e riscos:** Mant�m LENGTH_TOKENS e LENGTH_HINTS intactos; o limite final de tokens continua restrito por reply_token_limit() e max_tokens.
- **Testes:** Executados via .\.venv\Scripts\python.exe -m unittest tests/test_jukebox.py tests/test_signals.py tests/test_core.py a partir de backend/ (Ran 68 tests ... OK).
- **Release / Tag:** v2.50.5
- **Pr�ximo passo:** Avaliar em cen�rios reais da Cal�ope e identificar novas otimiza��es caso necess�rio.

## Etapa 4 � Compress�o do Prompt e Truncagem do Tracker (Conclu�da � v2.50.6)
- **Arquivos alterados:** backend/app/prompts.py, backend/tests/test_core.py.
- **Comportamento:** Condensa as instru��es de new_npcs, character_notes, memories e regras de eventos reais em analysis_messages() e reduz o limite de truncagem de reply no tracker de 2500 para 1500 caracteres, adicionando valida��o em test_core.py.
- **Premissas e riscos:** Mant�m o esquema JSON e os campos esperados pelo normalizador; respostas longas do GM com mudan�as no final podem ser cortadas antes dos 1500 caracteres.
- **Testes:** Executados via .\.venv\Scripts\python.exe -m unittest tests/test_jukebox.py tests/test_signals.py tests/test_core.py a partir de backend/ (Ran 68 tests ... OK).
- **Release / Tag:** v2.50.6
- **Pr�ximo passo:** Avaliar em uso real e avan�ar para filtros determin�sticos adicionais em Python caso necess�rio.

## Etapa 5 � Filtro Determin�stico de Entidades e Re�so de Estado no Tracker (Conclu�da � v2.50.7)
- **Arquivos alterados:** backend/app/engine.py, backend/tests/test_core.py.
- **Comportamento:** Filtra determin�sticamente new_npcs e new_locations j� conhecidos (incluindo nome do jogador, localiza��o atual e duplicatas dentro do mesmo turno) em mem�ria antes de persistir no reposit�rio, al�m de reutilizar state e npcs j� carregados em send() ao chamar _analyze().
- **Premissas e riscos:** Mant�m find_npc() como guarda final no reposit�rio e preserva a normaliza��o de nomes existente em normalize_updates().
- **Testes:** Executados via .\.venv\Scripts\python.exe -m unittest tests/test_jukebox.py tests/test_signals.py tests/test_core.py a partir de backend/ (Ran 68 tests ... OK).
- **Release / Tag:** v2.50.7
- **Pr�ximo passo:** Avaliar em uso real e verificar novos pontos de triagem determin�stica (como eventos/calend�rio ou mem�rias repetidas) se necess�rio.
## Etapa 6 — Extração Determinística de Bloco de Status e Cabeçalho de Cena (Concluída — v2.50.8)
- **Arquivos alterados:** backend/app/statusbook.py, backend/app/engine.py, backend/tests/test_statusbook.py.
- **Comportamento:** Amplia KNOWN e adiciona extract_scene_header() em statusbook.py para extrair deterministicamente location, time, day, ranking e credits de blocos de status e cabeçalhos de cena de qualquer card, preenchendo o estado em engine.py sem depender da LLM.
- **Premissas e riscos:** Preserva campos customizados de cards (como Rank de ano/título) sem colidir com cabeçalhos genéricos de ranking.
- **Testes:** Executados via .\.venv\Scripts\python.exe -m unittest tests/test_statusbook.py tests/test_core.py tests/test_signals.py tests/test_jukebox.py a partir de backend/ (Ran 72 tests ... OK).
- **Release / Tag:** v2.50.8
- **Próximo passo:** Avançar para a Etapa 7 (preenchimento determinístico do estado inicial na abertura da partida).

## Etapa 7 — Preenchimento Determinístico do Estado Inicial na Abertura (Concluída — v2.50.9)
- **Arquivos alterados:** backend/app/statusbook.py, backend/app/conversations.py, backend/tests/test_statusbook.py.
- **Comportamento:** Cria seed_opening_state() em statusbook.py e integra em conversations.py para popular location, time, day, card_status e scene_npcs (além de marcar NPCs presentes como met=True) diretamente a partir da mensagem de abertura de qualquer card.
- **Premissas e riscos:** Usa correspondência genérica por cabeçalho, rótulos de cena (Scene:, Location:, Local:, Cenário:) e nomes de NPCs com filtragem de stopwords.
- **Testes:** Executados via .\.venv\Scripts\python.exe -m unittest tests/test_statusbook.py tests/test_core.py tests/test_signals.py tests/test_jukebox.py a partir de backend/ (Ran 73 tests ... OK).
- **Release / Tag:** v2.50.9
- **Próximo passo:** Avançar para a Etapa 8 (filtro de menções soltas e perguntas puras no disparo do tracker).

## Etapa 8 — Filtro de Menções Soltas e Perguntas Puras no Tracker (Concluída — v2.50.10)
- **Arquivos alterados:** backend/app/signals.py, backend/tests/test_signals.py.
- **Comportamento:** Refina needs_tracking() para ignorar trechos entre aspas, sentenças interrogativas puras do jogador e palavras-chave acompanhadas de negação/rumor/hipótese sem verbo de ação concreto ou valor numérico, reduzindo chamadas desnecessárias do tracker.
- **Premissas e riscos:** Mantém disparo imediato para transações reais, dano/cura, deslocamento, aquisição de itens, recursos e apresentação de novos personagens.
- **Testes:** Executados via .\.venv\Scripts\python.exe -m unittest tests/test_signals.py tests/test_statusbook.py tests/test_core.py tests/test_jukebox.py a partir de backend/ (Ran 74 tests ... OK).
- **Release / Tag:** v2.50.10
- **Próximo passo:** Avançar para o Ponto 4 (redução de redundância textual em system_text e volatile em backend/app/prompts.py).
## Etapa 10 — Deduplicação de Notas de Personagem e Memórias por Pontuação (Concluída — v2.50.12)
- **Arquivos alterados:** backend/app/engine.py, backend/app/memory.py, AGENTS.md, README.md.
- **Comportamento:** Ignora notas de personagem vazias ou repetidas no mesmo turno em `engine.py` e evita gravar memórias duplicadas que diferem apenas por pontuação final em `memory.py`.
- **Premissas e riscos:** Mantém o comportamento de `_remember_exchange()` quando nenhuma memória nova é adicionada.
- **Testes:** Executados via `.\.venv\Scripts\python.exe -m unittest tests/test_core.py tests/test_signals.py tests/test_statusbook.py tests/test_jukebox.py` a partir de `backend/`.
- **Release / Tag:** v2.50.12
- **Próximo passo:** Avaliar próximos pontos de otimização determinística na engine.
## Etapa 11 — Filtragem Determinística de Compromissos Vazios ou Duplicados no Turno (Concluída — v2.50.13)
- **Arquivos alterados:** backend/app/engine.py, AGENTS.md, README.md.
- **Comportamento:** Normaliza e filtra compromissos (`appointments`) vazios ou repetidos no mesmo turno antes de chamar `worldtime.add_event()`.
- **Premissas e riscos:** Mantém a contagem exata de dias (`days_from_now` / `when`) antes do avanço do relógio em `_move_clock()`.
- **Testes:** Executados via `.\.venv\Scripts\python.exe -m unittest tests/test_core.py tests/test_signals.py tests/test_statusbook.py tests/test_jukebox.py` a partir de `backend/`.
- **Release / Tag:** v2.50.13
- **Próximo passo:** Avaliar próximos pontos de otimização determinística na engine.
## Etapa 12 — Cache Local de NPC e Filtro de Delta Zero em relationship_changes (Concluída — v2.50.14)
- **Arquivos alterados:** backend/app/engine.py, AGENTS.md, README.md.
- **Comportamento:** Ignora entradas sem `event` com `delta == 0` ou nome de NPC vazio fora do modo `character`, e reutiliza cache local por turno para `find_npc()` em `relationship_changes`.
- **Premissas e riscos:** Mantém `reputation.delta_for()`, `max_step` e o limite `[-100, 100]` intactos.
- **Testes:** Executados via `.\.venv\Scripts\python.exe -m unittest tests/test_core.py tests/test_signals.py tests/test_statusbook.py tests/test_jukebox.py` a partir de `backend/`.
- **Release / Tag:** v2.50.14
- **Próximo passo:** Avaliar próximos pontos de otimização determinística na engine.
## Etapa 13 — Normalização e Filtro Determinístico de Quests no Turno (Concluída — v2.50.15)
- **Arquivos alterados:** backend/app/engine.py, AGENTS.md, README.md.
- **Comportamento:** Normaliza `title`, `status` e `notes` em `updates["quests"]`, deduplica entradas repetidas no mesmo turno e ignora atualizações idênticas às quests já persistidas em `state["quests"]` antes de chamar `apply_state_updates()`.
- **Premissas e riscos:** Mantém compatibilidade integral com `apply_state_updates()` e não altera quests novas ou com mudança real de status/notas.
- **Testes:** Executados via `.\.venv\Scripts\python.exe -m unittest tests/test_core.py tests/test_signals.py tests/test_statusbook.py tests/test_jukebox.py` a partir de `backend/`.
- **Release / Tag:** v2.50.15
- **Próximo passo:** Avaliar próximos pontos de otimização determinística na engine.
## Etapa 14 — Consolidação de Quantidades em inventory_add e inventory_remove no Turno (Concluída — v2.50.16)
- **Arquivos alterados:** backend/app/engine.py, AGENTS.md, README.md.
- **Comportamento:** Consolida itens com o mesmo nome normalizado (e ignora quantidades nulas/negativas ou nomes vazios) em `inventory_add` e `inventory_remove` antes de `apply_state_updates()`.
- **Premissas e riscos:** Mantém a soma exata das quantidades no inventário e no log de alterações em um único item consolidado.
- **Testes:** Executados via `.\.venv\Scripts\python.exe -m unittest tests/test_core.py tests/test_signals.py tests/test_statusbook.py tests/test_jukebox.py` a partir de `backend/`.
- **Release / Tag:** v2.50.16
- **Próximo passo:** Avaliar próximos pontos de otimização determinística na engine.
## Etapa 15 — Filtro Determinístico de status_changes no Turno (Concluída — v2.50.17)
- **Arquivos alterados:** backend/app/engine.py, AGENTS.md, README.md.
- **Comportamento:** Descarta entradas vazias/inválidas e deduplica alterações repetidas de `status_changes` no mesmo turno antes de chamar `statusbook.apply_changes()`.
- **Premissas e riscos:** Preserva a ordem das alterações válidas e o comportamento padrão de `statusbook.apply_changes()`.
- **Testes:** Executados via `.\.venv\Scripts\python.exe -m unittest tests/test_core.py tests/test_signals.py tests/test_statusbook.py tests/test_jukebox.py` a partir de `backend/`.
- **Release / Tag:** v2.50.17
- **Próximo passo:** Avaliar próximos pontos de otimização determinística na engine.
## Etapa 16 — Filtro e Deduplicação de resource_changes e system_changes (Concluída — v2.50.18)
- **Arquivos alterados:** backend/app/engine.py, AGENTS.md, README.md.
- **Comportamento:** Remove entradas vazias/inválidas e deduplica itens repetidos em `resource_changes` e `system_changes` (injetando `day` quando `step` está presente) antes de chamar `resources.apply_tracker()` e `systems.apply_changes()`.
- **Premissas e riscos:** Mantém inalteradas as regras de habilidades/combate em `resource_changes` e o cálculo de `day` em `system_changes`.
- **Testes:** Executados via `.\.venv\Scripts\python.exe -m unittest tests/test_core.py tests/test_signals.py tests/test_statusbook.py tests/test_jukebox.py` a partir de `backend/`.
- **Release / Tag:** v2.50.18
- **Próximo passo:** Avaliar próximos pontos de otimização determinística na engine.
## Etapa 17 — Normalização e Filtro de new_npcs no Turno (Concluída — v2.50.19)
- **Arquivos alterados:** backend/app/engine.py, AGENTS.md, README.md.
- **Comportamento:** Normaliza campos de texto de `new_npcs`, descarta entradas sem nome, descrição ou personalidade e deduplica nomes repetidos no mesmo turno antes de consultar `find_npc()` e chamar `add_npc()`.
- **Premissas e riscos:** Mantém inalterada a checagem de existência prévia no repositório (`find_npc()`) e a preservação de `appearance` quando informada.
- **Testes:** Executados via `.\.venv\Scripts\python.exe -m unittest tests/test_core.py tests/test_signals.py tests/test_statusbook.py tests/test_jukebox.py` a partir de `backend/`.
- **Release / Tag:** v2.50.19
- **Próximo passo:** Avaliar próximos pontos de otimização determinística na engine.
