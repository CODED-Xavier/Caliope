# Calíope 3.0: code audit and action plan

Audit of branch `caliope-gemini-fixes` at v3.0.0 (c384a24), written 29/11/2026. The audit itself changed no code.
**Since then, Stage 0 (B1 to B4, B16, B17), Stage 1 (B5 to B14) and Stage 2 (B15, B18 to B22, S1 to S6) are fixed** (see section 8). Their rows below describe
the old behaviour.

**How sure each item is**
- **Reproduced**: run on a throwaway in-memory app (your saves were not touched).
- **Read**: seen in the code, not run. Check before fixing.

**Effort**: S = part of a session, M = one session, L = several sessions.

**Limits**: the app was not played in a browser and the real model was not run. The stylesheet and the
`pt-BR.json` file were scanned by script, not read line by line. The 520 skill folders were counted, not read.

---

## 1. What matters most

1. **`Caliope.exe` cannot start** (B1). `Play.bat` is not affected.
2. **One button deletes your character's own skills** (B2).
3. **Card editor: some boxes erase the comma or space while you type** (B3).
4. **Undo, Continue and Stop** skip protections that a normal reply has (B5 to B7).
5. The model is still asked to **count and bookkeep** (section 7). Moving that into code is the largest gain
   in both speed and coherence.

---

## 2. Bugs

### Serious (fix first)

| # | What happens | Where | Sure | Fix | Effort |
|---|---|---|---|---|---|
| B1 | `Caliope.exe` crashes at start: it imports `prepare_lmstudio`, which no longer exists. The GitHub release workflow would publish this broken exe. | `backend/desktop.py:16` and `:31` | Reproduced | Remove the import and the call. Add a test that imports `desktop`. | S |
| B2 | Sheet tab, "↻ Update from the card" (resources) replaces all skills with the card's. Skills you wrote are gone. | `backend/app/main.py:1610` | Reproduced | Keep skills marked `own`, add the card's. | S |
| B3 | Card editor: "Starts with", "Fixed scenes" and a place's "Other names" are cleaned on every key press, so a typed comma, space or new line disappears. Only pasting works. | `frontend/src/components/CardExtras.jsx:88`, `:93`, `:290` | Read | Keep the typed text; split it when the box loses focus. | S |
| B4 | Settings: decimal boxes cannot be typed ("0." turns into 0 and the dot vanishes): top_p, min_p, repeat penalty. Emptying a number box sets 0. | `frontend/src/components/SettingsModal.jsx:36` | Read | Keep the text while typing; convert on save. | S |

### The game turn

| # | What happens | Where | Sure | Fix | Effort |
|---|---|---|---|---|---|
| B5 | Undo or Regenerate keeps the status values and "characters met" from the removed reply: both are saved before the undo copy is taken. | `engine.py:918` to `:934` | Read | Take the copy first. | S |
| B6 | "Continue ▸" has no stop words, does not cut lines written in your name and does not check invented family ties. | `engine.py:458` | Read | Run the same clean-up as a normal reply. | M |
| B7 | A reply cut by Stop or by an error is saved raw: no undo copy, `[[fight]]` and `[[move]]` tags stay visible, your lines are not cut. | `engine.py:891` | Read | Same shared clean-up. | M |
| B8 | With a big card, old rounds can leave the prompt before they are summarized: the summary folds by half the window, but the room left is much smaller. | `engine.py:1306` | Read | Fold by the room really left for history. | M |
| B9 | Any message starting with `/roll` or `/wait` counts as the command (also "/rolling…"). | `engine.py:205`, `:375` | Read | Require a space or the end after the word. | S |
| B10 | A "FACT:" line from the model is saved as fixed truth whenever your message has no "?". | `engine.py:320` | Read | Save facts only from `/fix`. | S |
| B11 | Day number ignores the calendar's starting hour and day length, so "once a day" and "protected until day N" can be off. Three places. | `main.py:725`, `:1402`; `engine.py:1251` | Reproduced | Use `worldtime.day_index` (+1) everywhere. | S |
| B12 | "📋 New jobs" waits for the model without locking the turn, then saves the old state over whatever changed meanwhile. | `main.py:716` | Read | Read the state again after the model answers. | S |
| B13 | Scene pictures match a character by the first word of the name, so "Professor X" can match another professor. | `engine.py:1053` | Read | Match the full name, then a unique surname. | S |
| B14 | A narrated "reward of 50 gold" can become a Buy button. | `shop.py:42` | Read | Require an offer word and an item name. | S |

### Saves, cards and files

| # | What happens | Where | Sure | Fix | Effort |
|---|---|---|---|---|---|
| B15 | A save point (⑂) loses the kept pictures (map bag) and the closed Cantos. | `conversations.py:536` | Pictures: reproduced. Cantos: read | Copy both tables. | S |
| B16 | "✨ Generate" on an **existing** card replaces the whole card, characters and pictures included, with no warning. Saving keeps the replacement. | `ScenarioModal.jsx:272` | Read | Ask first, or only for new cards. | S |
| B17 | Escape or a click outside closes the card editor and throws away unsaved edits. | `Modal.jsx` | Read | Ask before closing when something changed. | S |
| B18 | Translating a card also translates route scene texts that hold `[if …]` / `[one of]` marks, which can break branches. | `translate.py:75` | Read | Protect bracketed marks. | M |
| B19 | At start the app force-closes the process numbers it saved last time without checking they are still the engine. After a reboot another program can have that number. | `runtime.py:323` | Read | Check the process name first. | S |
| B20 | The screen offers 40 MB songs and the rulebook reader stops at 120 MB, but the upload limits say 100 MB and 200 MB. | `main.py:346`, `rulebooks.py:29` | Read | One limit each. | S |
| B21 | Clicking a portrait in the story likely opens two big viewers, one over the other. | `Story.jsx`, `Lightbox.jsx` | Read | Keep one. | S |
| B22 | Renaming a Canto or picture that does not exist answers "OK" with nothing. | `cantos.py:84`, `:185` | Reproduced (Canto) | Return "not found". | S |

### Small
- Engine warm-up can overlap a message being sent (no lock).
- The status block read from a reply does not run the "full bar raises the grade" step.
- Journal "Forget" deletes a memory with no confirmation and ignores errors.
- Double-clicking "Save card" on a new card can create two.
- The card's calendar number boxes (hours in a day, start date) still jump to a default when emptied.

---

## 3. Security and privacy

The app is local only (the Host/Origin guard is in place), so none of these is urgent.

| # | Item | Fix |
|---|---|---|
| S1 | `GET /api/settings` sends the saved API, PixAI and R2 keys back in full (reproduced). | Send "set / not set"; keep the key when the box is left alone. |
| S2 | Port 3000 is allowed as an origin although nothing here uses it (`main.py:116`). | Remove it. |
| S3 | Installing a skill from a link follows redirects without re-checking the address, and downloads everything before checking the size (`skills.py:212`). | Check each redirect; stop at the limit. |
| S4 | Installing a skill with an existing name replaces it silently. | Ask first. |
| S5 | `build_exe.py` copies `backend/data` (saves **and keys**) into `Caliope/data` on first build. Sharing that folder shares them. | Warn in the build output, or do not copy keys. |
| S6 | Daily backups copy only `rpg.db`: card pictures, portraits, music and kept pictures are not in them. | Say so in Settings, or add them. |

---

## 4. Leftovers from the removed tabletop mode, and dead code

**Visible to the player (fix these)**
- Tour: "roleplay and **tabletop** stories" (`Tour.jsx`).
- Help texts: Resources mentions "enemy casters" and the "Combat tab"; Jukebox mentions boss music and a victory song.
- Rules window: new books default to "D&D 5e", with D&D SRD examples.
- Desktop shortcut description says "tabletop stories".
- Error messages say "LM Studio" even with the built-in engine.
- The example card `dnd5e-fantasy.json` ("D&D 5e style") still ships.

**Inside the AI prompts (costs tokens and confuses the model)**
- `GM_RULES`, `describe_state`, `describe_player` still talk about HP, AC, ability modifiers and DCs for "adventure" cards.
- The card generator asks for D&D stats and AC.

**Code nobody uses**
- Python imports `read_pdf`, `read_text` (`main.py`), `_url` (`scenarios.py`); `_LIBRARY` in `main.py`.
- `arsenal.note_reply` (only tests use it; `engine.py` repeats the logic). Keep one.
- Combat remains in `engine.py` (`PREPARE_KINDS` "combat", ⚔ marks, scene-picture trigger), `resources.py`
  ("round" regeneration, range, hit bonus, grid squares), `checks.py` (5e sheet branch), `db.py` (`maps` table),
  `translate.py` (`maps`, `monsters`, `enemies`, `token`), `Chat.jsx` (`combat-card`).
- Endpoints with no button: `settings/reset`, `memories/search`, `memories/reindex`, `skills/rescan`.
- `api.js` methods never called: `models`, `cardPicturesBrowse`, `cardPicturesScan`, `continueUrl`, `state`.
- Help text `setup_abilities` is never shown.
- Unused pieces: `roll4d6` in `SetupView.jsx`; `onSkills`/`onRulebooks` passed to `Sidebar` but ignored.
- About **194 of 621 style names** in `styles.css` appear in no screen (5e sheet, builder, battle grid, companions).
- `pt-BR.json`: 65 texts and 8 patterns are about the removed mode. (A wider scan found 629 texts not written
  literally in the code, but that number is too high: do not delete from it without checking each.)
- Two different limits share the name `MAX_SKILLS` (3 skill packs per card, 8 character skills): rename one.
- Two ways to open the "pick a file" window (`picker.py`, `modelhub.py`); `log_tail` and `_log_tail` in `runtime.py`.

---

## 5. Files

**Superfluous (tracked in Git)**
- `backend/skills`: 520 general-purpose skills, 1,349 files, 18 MB, mostly unrelated to roleplay. Largest item.
- `docs/superpowers/` (6 old plans) and `docs/FRONT-INVENTARIO.md` (before the 2.0 screens).
- `card/`: material for one card, including two text files the app never reads.
- `start-backend.bat`, `start-frontend.bat`, `build-frontend.bat`: developer shortcuts beside `Play.bat`.
- `AUDIT.md` (old audits) and this file: keep one place for audits.

**On your PC only (not in Git). Nothing here was deleted; check before removing.**
- `LocalRPG/` (105 MB, name before the rename), `build/` (66 MB, rebuildable).
- `backend/data/window` (529 MB) and `backend/data/webview` (265 MB): the app window's browser profiles.
- `backend/data/compendium` (8 MB, 5e), old `rpg-before-*.db` copies.
- `Caliope/` (115 MB) is the built exe **and its own saves** once used. Do not delete blindly.

**Missing**
- A test that imports `desktop.py` / `build_exe.py` (would have caught B1).
- Any screen test: B3, B4 and B21 cannot be caught today. `check-names.mjs` only finds undeclared names.
- Direct tests for `conversations.py`, `memory.py`, `personas.py`, `picker.py`.
- A `LICENSE` file, if the repository is public.
- `docs/Decisoes.md` still opens with unfinished work from 2.51; update or remove that section.

---

## 6. Other improvements

- **Split `main.py`** (2,005 lines) into route files; move picture, character-fill and R2 logic out of the endpoints. L
- **One prompt budget function.** Four separate limits now interact (55% cap, history shedding, lore fitting,
  history budget). One function that gives each block its share is easier to measure and tune. M
- **One reply clean-up function** used by send, regenerate, continue and stop (fixes B6, B7). M
- `prompts.VOLATILE_ORDER` silently drops a block whose name is not listed: fail loudly in tests. S
- Rename tests by feature (`test_part1…7`, `test_step4`, `test_leftovers`). S
- "Lumencia" is named in code (fight preset, a button, a sheet template). Move the numbers into card or rule-set data. S
- Import character cards saved as PNG (the common sharing format). M

---

## 7. More in code, less in the model

### Today
Already done by code: dice, fight EXP, resources, shop, calendar, checks, reputation numbers, status block,
card sheet systems.

Still left to the model: a second call (the **tracker**, about 1,350 tokens, about 13 s) asks it to report HP and
gold changes, items, quests, places, time, weather, mood, relationship events, new characters, notes and
memories. For "Grade [EXP/100]" fields it is even asked to **add the EXP and write the new total**. The word list
that decides whether to run it (`signals.py`) includes very common words (take, enter, leave, head), so it likely
runs on most turns.

### Target: code decides, the model narrates
```
your message
  → 1. code reads the intent (speak, act, think, ask; target; item; power; place)
  → 2. code applies the rules (can you? what does it cost? does it succeed?)
  → 3. code writes a short ruling: "Outcome: the spell works, -3 Mana. Mira is wary of you."
  → 4. the model only narrates that ruling, in character
  → 5. code checks the reply and updates the game
```

### Steps (each one is useful on its own)

| # | Code takes over | How | The model still does | Effort |
|---|---|---|---|---|
| M1 | **EXP and card numbers** | A rule table in the rule set (study, training, breakthrough), like Fight EXP. The model never writes a total. | Nothing, or names the event | M |
| M2 | **Time, date, appointments** | Minutes per kind of exchange; "sleep until…", "meet on Friday" parsed by `worldtime`. | Nothing | M |
| M3 | **Place and mood** | Match your movement words against the card's places; mood from keywords and fight state. | Nothing | M |
| M4 | **Money and items** | Only buttons and short tags (`[[give: item]]`), applied by code and shown with an Undo. Remove the tracker's `gold_change` and `inventory_*`. | Writes the tag | M |
| M5 | **Tracker on demand** | Per-question triggers instead of one word list. Relationship: ask only when you did something to a character who is present (choose one event from a fixed list). New names: code spots them and offers "Add Mira?". | Fills a profile only when you click | M |
| M6 | **Success and failure** | Code spots a risky action, compares tiers/stats (tables stored in the card), rolls, and states the outcome **before** the narration. | Narrates the result | L |
| M7 | **Scene director** | Code picks who is present and who speaks (place, calendar, schedules in the card), and writes one attitude line per character from the relationship level and goals. | Voices those characters | L |
| M8 | **Reply guard** | Besides today's checks (your lines, family ties): powers not on a sheet, wrong amounts, absent characters speaking, wrong day. Trim the sentence or show a warning. | Nothing | M |
| M9 | **Smaller prompt** | Send only the rules, people and facts that M7 says matter now. | Reads less | M |

**Expected gain**: when the tracker is not needed, up to about 13 s per turn; M9 shortens reading time
(65 to 107 tokens/s on your machine). These are expectations, not measurements.

**Risks**
- Reading free text with rules misses things, in two languages. Every automatic change needs a visible line with Undo.
- An 8B model may forget tags. Before removing a tracker question, measure with `backend/tools/measure.py`.
- Keep it generic: tables, schedules and goals come from card data, never from a card name in code.
- This stays roleplay: no grid, tokens or new D&D rules (`docs/Decisoes.md`). M6 is opt-in per card.

---

## 8. Action plan (one task per session)

**Stage 0: urgent**
- [x] B1 exe start + import test (the exe itself was not rebuilt)
- [x] B2 keep own skills
- [x] B3, B4 typing in card editor and Settings
- [x] B16, B17 no silent loss in the card editor

**Stage 1: the turn**
- [x] One clean-up function: B5, B6, B7
- [x] B8 summary before rounds drop (tested with the fake model; still to check in real `Prompt budget` lines)
- [x] B9 to B14

**Stage 2: saves, files, safety**
- [x] B15, B18 to B22, small items (the engine warm-up overlap was left: it is on purpose)
- [x] S1 to S6 (S5 and S6 are warnings; nothing was added to the backups)

**Stage 3: cleanup** (tests before and after each)
- [x] Visible tabletop texts and prompts (section 4; HP, gold, dice and DCs stay)
- [x] Dead code, styles, translations (kept on purpose: the ⚔ cards and marks of old saves and narrated fights, the keys translation must not touch, saved ability range and bonus; texts not about tabletop that are not found literally were left in pt-BR.json)
- [x] Repository files: 517 skills removed (the 3 the Hollow Crown card uses stay), D&D example card (a copy stays as a test fixture), `docs/superpowers`, `docs/FRONT-INVENTARIO.md`. `card/`, the developer `.bat` files and `AUDIT.md` stay

**Stage 4: code over model**
- [ ] Measure first: how often the tracker runs and what it really changes
- [x] M1 → M2 → M3 → M4 → M5 (3.1.0)
- [x] M8, M9 (3.8.0, 3.9.0)
- [x] M6, M7 (design them with you first) (3.3.0 to 3.5.0; 3.6.0 and 3.7.0)

At the end of each stage: run the tests, play a few turns, then commit and tag when you ask.
