# Audit 3: Calíope 3.0 (November 2026)

Scope: the roleplay-first restructuring (docs/PLANO-CALIOPE-2.md). Method: the test suite, the real model on an
RX 580 8 GB (Stheno 8B Q4, window 8192) on a copy of the saves, and a click-through of the screens on a copy of the app.

## Measured
| What | Before | After |
|---|---|---|
| Tokens read by a normal turn | 1,500 to 2,000 (22 to 30 s) | about 140 (2.7 s) |
| Writing speed | 12.1 tokens/s | 14.4 tokens/s |
| Opening a game (5,500 tokens) | 61 s | 0.5 s once saved to disk |
| Tracker | about 1,300 read, 600 to 900 written | about 570 to 900 read, 300 written |
| Canon questions (10) | card facts never reached the question | 9/10 by words, about 8/10 read by hand |
| Built interface | 1,577 KB | about 800 KB |

## Found and fixed
- The tracker copied its own example ("the festival is on Sunday") into real appointments and re-reported known
  characters with invented details.
- A question to the Aedo could save the model's own invention as a story fact.
- Starting a game blanked the screen after combat was removed (music player). `frontend/check-names.mjs` now checks.
- The warm-up read a prompt that the next turn could not reuse.

## Not done or not verified
- The 30-turn game of the plan's exit criteria was not played; figures come from 2 to 5 turn runs.
- Tracker instructions are about 400 tokens but its input with the card's fields is still above 400.
- The canon target (9 of 10, strict) is not met reliably; story temperature was left as it was.
- A reply that speaks for a character who is not in the scene is not checked (only the player's lines are cut).
- The README is about 42 KB, above the plan's 25 to 30 KB.
- The GitHub workflows have not run yet.

---

# Audit 2: v2.0 to v2.11 (November 2026)

Scope: everything added since v2.0. On the backend that covers cards with starts and routes, picture folders, R2, .caliope
files, the Muse, Cantos, backups, voice, Personas, filling the character boxes, the sheet from chat, Places, the PC scan,
✨ correct, the app window and the dialogs. On the frontend it covers every screen, the in-app dialogs and the new
English / PT-BR layer. The review used three methods:
- reading the code;
- static checks (ruff with the pyflakes, bugbear and async rules);
- a browser sweep of every screen in PT-BR against a stand-in server.

Each fix below has a regression test. The full suite passes: 245 tests here, plus the PC's own run.

## Fixed

| # | Area | Problem | Fix |
|---|------|---------|-----|
| 1 | Bug (high) | A card start whose name began with "Alt" (for example "Alt ending") or was "Default" put the server in an endless loop. Saving or importing such a card froze the app. The loop kept adding "-x" to an id that still started with `alt-`. | Such ids get a `start-` prefix instead (`start-alt-ending`). Only real duplicates get "-x". |
| 2 | Bug (medium) | .caliope files did not carry **Places** pictures (Places came after the file format). A friend opening a shared card saw broken place pictures, because they pointed at the sender's PC. | Place pictures are packed and unpacked like character pictures. Public links stay links. |
| 3 | Bug (medium) | A place picture was shown again every time the tracker reworded the location ("Grand Hall" → "Grand Hall, by the fire"). The chat and the map bag filled with copies. | The picture appears only when the story reaches a *different* place of the card, or when the game has no scene picture yet. |
| 4 | Bug (medium) | A .caliope import that failed after unpacking left a card named "Importing…" behind, with its pictures. | The half-made card and its picture folder are removed. The error is shown. |
| 5 | Robustness (medium) | A .caliope file could hide a huge `card.json` (a zip bomb). Only pictures had a size check. | `card.json` is limited to 20 MB before it is read. |
| 6 | Security (low) | "Upload this card's pictures to R2" built file paths from the card's picture links without checking them. A crafted card (`/api/cardpics/5/../../x`) could make it read a file outside the card's folder and upload it to your bucket. A missing picture crashed the upload. | Paths are resolved and must stay inside the card's folder. Missing pictures are skipped. |
| 7 | Security (low) | The picture-folder import accepted any folder name in its "pick who they are" list, including `../` paths outside the chosen folder. | Only folders the scan listed can be assigned. |
| 8 | Bug (low) | ✨ Correct my text: models often wrap their answer in quotes. That turned a plain action into *speech* ("I walk to the door" → "\"I walk to the door.\""). | Wrapping quotes are removed when your text had none. |
| 9 | Bug (low) | The PC scan read graphics cards from `ControlSet001`. On some PCs that is not the active configuration, so the card or its memory could be missed. | Reads `CurrentControlSet`. |
| 10 | Translation | About 30 messages built from names and numbers ("Delete \"Lyra\"?", "Uninstall X?", "3 min ago", "Every 3 replies"…), plus lowercase labels (relationship levels, conditions, music moods), stayed in English in PT-BR. | Added. Patterns are now tried from the most specific to the least. Before, "Not enough {0}" could swallow "Not enough gold: you have 3." and give a wrong sentence. |
| 11 | App window | Play.bat retried installing the window package on every start when it could not be installed (for example on a Python version without a ready package). That added seconds and a network call to each start. | Tried once. Delete `backend\.venv\window-tried` to try again. Without it the Edge window is used, as before. |
| 12 | Code health | 13 unused imports and a duplicated word in the shop's skip list. | Removed. |

## Checked, no change needed
- Every browser popup (`confirm`, `prompt`, `alert`) is replaced by Calíope's own dialogs. None of the 23 places reads the event after waiting for an answer (that would have broken "stop the click here").
- The translation layer never touches story text, chat bubbles, what you type, or values sent to the AI. Option values, card data and the language of the story stay as they are; only what is displayed changes.
- Starts, Cantos (closing, undo and rewind into a closed Canto), Personas (size limit, missing persona), the Muse's character merge, and the sheet-from-chat guards (setup "card" only, once, first 4 turns).

## Not tested on real hardware yet (needs the PC or a tester)
- The pywebview window on Windows: downloads ("Save file", exports) inside the window, and the file pickers.
- The PC scan's numbers on real Windows machines with AMD, NVIDIA and Intel graphics.
- PixAI, R2 with a real bucket, Piper voice downloads.

---

# Audit 1: code review (v1.0, November 2026)

Scope: the whole backend (FastAPI, SQLite, prompts, engine, memory, rulebooks, images, built-in engine, model downloads,
calendar) and the main frontend paths (chat streaming, settings, models, journal). Each finding was checked against the code,
and every fix has a regression test (`backend/tests/test_audit.py`, plus `test_worldtime.py` for the undo bug).

## Fixed

| # | Area | Problem | Fix |
|---|------|---------|-----|
| 1 | Performance (high) | Every reply stored a full copy of the sheet and all characters (undo data) inside the message's `meta`. Every read of the chat parsed all of them: 4–6 full reads per turn, plus the chat reload after each turn. A long game with a big card (dozens of NPCs with portrait lists) meant megabytes of JSON per turn, growing with every message. | Undo data now lives in its own compressed column (`messages.snapshot`, zlib, ~10x smaller) and is only read by undo, rewind, regenerate and save points. Old databases are migrated automatically on start. |
| 2 | Performance (high) | While the AI wrote, every message in the chat was redrawn about 60 times a second. The memoized messages received new function objects on each render, so the memo never held. Long chats got sluggish while streaming. | The chat now hands stable functions to the messages, so only the reply being written is redrawn. |
| 3 | Performance (medium) | Rulebook search by meaning computed cosine similarity in pure Python over every passage of every attached book, and read all their texts, on every turn. That's ~0.3–0.6 s per turn for a full PHB. The player's message was also embedded twice per turn (memories and rules). | Vectors are compared with numpy, and only the best passages' texts are read. Both searches use the same query, and a small cache embeds it only once. |
| 4 | Performance (low) | Per-turn checks (status-block timing, tracker context, first scene picture) re-read the whole chat. The games list parsed every game's full card copy. | Small SQL queries now (`COUNT`, `LIMIT`, `json_extract`). SQLite now runs with `synchronous=NORMAL` (safe with WAL), so writes are faster. |
| 5 | Security (medium) | The app answered requests with any `Host` header. A web page could point its own domain at 127.0.0.1 ("DNS rebinding") and read or change your games. Other websites could also send upload requests to the app. | The middleware only answers to `127.0.0.1` / `localhost`. Requests that change something and come from another website's origin are refused. |
| 6 | Security (medium) | Portrait downloads checked the link, then followed redirects without checking them again. A card's portrait link could redirect into your home network. The whole file was also loaded into memory before the 8 MB limit was checked. | Every redirect hop is validated, the download stops at 8 MB, and the image type is read from the bytes, not from the server's label. An HTML page labelled as PNG is refused. |
| 7 | Bug (medium) | **Undo** did not restore the state changed *before* your message. So undoing a combat action kept its dice results (HP lost, enemy turns), and undoing a `/wait` kept the time skip. | Undo restores it (fixed while building the calendar). |
| 8 | Bug (medium) | Changing the embedding model (or adding one later) left every older memory and rulebook passage without vectors for it, so search by meaning silently found nothing old. | On start and whenever the embedding model changes, the app embeds what is missing in the background, once the model server answers. |
| 9 | Bug (medium) | Undo, deleting a game, editing the sheet and adding/removing appointments were accepted while a reply was being written. The running turn then overwrote the change or wrote into a deleted game. | Refused with "Wait for the current reply to finish". |
| 10 | Bug (low) | A save point made just before a fight action or time skip included that action's effects. | The save point uses the first undo data after the message, whichever message carries it. |
| 11 | Bug (low) | A rulebook being read when the app closed stayed "processing" forever. | Marked as interrupted on start, with instructions. |
| 12 | Bug (low) | Matching tracker names to characters used substrings: "Al" matched "Albert", so relationship changes could land on the wrong NPC. | Whole-word matching ("Varro" still finds "Captain Varro"). |
| 13 | Bug (low) | A number like `1e999` from the model crashed the tracker step. | Treated as 0. |
| 14 | Bug (low) | The tracker could crash with an index error if no exchange qualified (an edge after interrupted replies). | Guarded. |
| 15 | Prompt (medium) | With a calendar, the core rules still told the GM to "let time pass naturally with travel, rest and long scenes", which contradicts the calendar rules. | With a calendar on, that rule is replaced by "keep time consistent with the GM notes". |
| 16 | Prompt efficiency (medium) | With a card like Lumencia, the fixed part of the prompt was ~4,400 of 8,192 tokens, leaving room for only 3–4 exchanges of history. About 630 of those tokens were the card's *example messages*, which only matter until the story has its own style. | Example messages are sent for the first 6 replies only, which frees ~300–800 tokens per turn for history. |
| 17 | Built-in engine | The engine log was appended forever, read whole every 1.5 s by the settings window, and a file handle leaked on each restart. | One log per start (the previous one is kept as `engine.log.1`), only the last 8 KB is read, and the handle is closed. |

## Fixed later (leftovers)

- **Memory search** keeps each game's vectors in memory between turns (re-checked by count and newest id, cleared on add/delete/reindex). Only the best hits' texts are read.
- **Re-sending an edited fight, trade, ability, rest or time-skip message** now undoes its old result (dice, gold, HP, clock) and sends only your words. A time skip still in the new words is applied again. A message that was only the app's result can't be re-sent; use Undo and act again.
- **Uploads have size limits**, checked while reading: pictures 8 MB, songs 100 MB, rulebooks 200 MB, skill zips 25 MB.

## Not changed (noted for later)

- **Token estimate:** the app estimates ~3.4 characters per token. That's safe, but ~15% pessimistic for English with Llama-3 tokenizers, so history is trimmed a bit earlier than needed. The built-in engine has a `/tokenize` endpoint that could make this exact.
- The real llama.cpp engine, PyInstaller build, FastAPI routes and Hugging Face downloads were checked by reading and with stand-ins. FastAPI isn't installed in the test environments, so the first real run is still on your PC.
