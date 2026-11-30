# M6: levels decide what you can do (design)

Status: approved. Piece 1 is built; its stats live in their own field, `card_stats` (app/cardstats.py), instead of the
`systems` list named in the build plan. Piece 2 is built (a game's sheet is picked from them). Piece 3 is not built.

## Why
Today the AI decides whether an action works and how big a gap in power is. On cards that have levels, code should
decide it from the card's own stats and the Combat Spectrums; the AI only narrates the result. A well-trained lower
tier should be able to beat a careless higher one.

## Not wanted
- Nothing about one card in the code: everything comes from card data.
- No change for cards without stats (an empty list = off).
- No D&D rules, grid or tokens.
- The AI never writes a stat's number.

## Decisions (owner)
| Layer (Lumencia) | Meaning | Job |
|---|---|---|
| Magic, Martial, Soul, Knowledge | natural talent, 1 to 10 | speed of growth (EXP); refinement of a spell |
| Body, Mana, INT, Divinity | trained level, D- to SSS+ | how strong |
| Circle and Aura tier | place in the world, theory and practice (magic and aura only) | what you can cast or do |

- A spell's strength comes from its circle, your Mana, how much mana you put in, and your Magic talent. A
  well-trained 2nd Circle can land a 2nd level spell more devastating than a 3rd Circle one.
- The zero aberration (rare): Martial 0 gives Magic 20, and Magic 0 gives Martial 20. The zero side is a total lock:
  no tier, its status stays at the lowest grade, it never trains.
- The sheet is filled by picking from lists, not by typing.
- Every card Calíope imports gets the same spaces; code and AI fill them and the owner checks.
- Stats are edited like the reference the owner shared: name, icon, colour, min / max / default, unit, description,
  levels with a prompt each, and per start.

## Three pieces, in this order
1. **Card stats** (this design).
2. **Sheet by selection**: the start screen picks from the stats; zero rules apply; locked stats get no EXP.
3. **Resolution (M6)**: code compares, applies the Combat Spectrums and states the result before the narration.
   The formula, the mana choice, dice and what is shown are designed before building it.

## Piece 1: card stats

### Approaches
| Way to fill | Trade-off |
|---|---|
| Code only | instant, invents nothing, misses loosely written cards |
| AI only | any writing style, but the 8B model invents things and is slow on big cards |
| **Code, then AI for the gaps, then you check (chosen)** | more to build; works on most cards without blind trust |

### A stat
| Field | Notes |
|---|---|
| Name, icon, colour | shown on the sheet |
| Kind | **number** (min, max, default, unit) or **ladder** (ordered steps, e.g. D- … SSS+, or Beginner … Master Apex) |
| Description | when it goes up and down, in words |
| Steps up and down | small, medium, big (default 2, 5, 10; on a ladder stat they are EXP) |
| Levels | name, range (numbers) or steps (ladder), the **level prompt**, and what it **unlocks** |
| Group | free label such as "talent", "status", "tier" |
| Typical value per tier | optional: what a character with only a tier is assumed to have |
| Starts | which starts use it (empty = all) |

Card-wide **zero rules**: "if stat X is 0, stat Y is N, and these stats are locked". Several or none.

Only the **current** level's prompt of each stat goes to the AI.

### Existing card parts
The app already has card "systems" stats (number or choice), resources (Mana pool) and `Grade [EXP/100]` sheet
fields. Piece 1 extends the card's own stat list instead of adding a second one where they overlap; old cards keep
working unchanged. How they map is checked before building.

### How it gets filled
- On import, code reads clear patterns at once (status block, "[1-10]", "D- to SSS+", "A > B > C", "1- to 9-Circle").
  Import does not wait for the AI.
- The card editor gets a **Stats** section like the reference, with "Fill the gaps with AI". The AI only fills empty
  fields and never overwrites. Cards already in the app use the same section.
- Nothing from the AI is saved until the owner saves the card. Zero rules are not guessed unless the card states them.
- Export and re-import in the app's own format keeps the stats.

### My calls (change any)
- The AI classifies an event as small, medium or big only; code adds the step. Wired into play in piece 3.
- Limit: 20 stats per card (the reference allows 7 per start, too few for Lumencia).
- Piece 1 changes nothing in play. It stores, edits and shows the stats.
- Divinity gets no tier ladder, since tiers count only for magic and aura.
- Icons come from a small fixed set shipped with the app (nothing online).

### Build plan (approved design; checked against the code)
The card's stat list already exists: `scenario["systems"]["stats"]` (`app/systems.py`, kinds number / choice / text,
up to 30, edited in `components/SystemsEditor.jsx`). Extend it; keep the limit of 30 (not 20).
1. `app/systems.py` `normalize`: kind `ladder`; icon, colour, unit, description, steps, levels (prompt, unlocks),
   group, per-tier value, starts; card-wide zero rules. Tests for bad data and old cards unchanged.
2. These new stats are **stored only**: play code (sheet, tracker, prompt) skips them until piece 2. Mark them so.
3. New `app/statfill.py`: read clear patterns on import; "Fill the gaps with AI" never overwrites.
4. `app/cardio.py` (import and export round trip), one endpoint for the AI fill.
5. `SystemsEditor.jsx`: the stat editor like the reference; help text, pt-BR lines, README, CHANGELOG.
Own branch from `stage4-m1-exp`; tests first; no commit until the owner asks.

### Done when
- Importing a card with clear patterns fills the list; a card without them leaves it empty.
- Lumencia's current card can be filled from the editor and corrected.
- Tests cover the reading, cleaning bad data, the AI never overwriting, and export / re-import.

## Piece 2: sheet by selection (built; not yet tried on screen by the owner)

Piece 2 is built as planned below, except: lists show "—" for none, and `enforce` takes the game's card.

**Goal:** on a card with stats, the sheet is filled by picking from lists; zero rules apply; locked stats get no EXP.

**How:** `app/cardstats.py` turns the card's stats into choices for the fields of the card's own sheet, and into a
`sheet_locks` map in the game state. Every writer of the sheet already receives the state, so each one skips the locked
fields. No AI call and no new prompt text.

**Constraints**
- A card without `card_stats` behaves exactly as today (same form, same values sent, no locks).
- Nothing about one card in the code: fields and stats are matched by name and group from the card's data.
- New visible text gets its pt-BR line and help text. README section updated in place; one CHANGELOG line.
- Own branch `m6-sheet` from `m6-card-stats`. The persona changes now uncommitted in the tree are committed first
  (they touch `SetupView.jsx`, `pt-BR.json`, README, CHANGELOG). No commit until the owner asks.
- Tests: `cd backend; .venv\Scripts\python -m unittest discover -s tests -t .`, before and after.
- Out of scope: level prompts in the AI's prompt, `per_tier`, the resolution of actions (all piece 3); the app's other
  sheet (`systems`: Origin, Gold, Year).

**Choices made here (change any)**
| Case | Behaviour |
|---|---|
| Stat with the same name as a sheet field (any case) | that field becomes a list (number: min to max; ladder: its steps, plus an EXP box if the field has a bar) |
| Ladder stats with no field of their own, when a field is named like their group (`Tier` and group `tier`) | that field shows one list per stat, each with "none"; saved as `Magic tier: 3-Circle; Sword: Beginner` |
| Field with no matching stat | typed, as today |
| Starting choice | the card's opening value; else the stat's "Starts at"; tier lists start at "none" |
| Zero rule | the stat's list also offers 0. At 0: the other stat takes the rule's value; locked tiers are removed; other locked ladders sit at their lowest step with 0 EXP; locked numbers sit at their minimum. The zero stat and the other stat are locked too |
| Sheet tab (✎ Edit the values) | same lists; locked fields greyed. Changing the zero value there lifts the lock |
| A value that is not in the list (old game, persona, chat) | kept and shown as an extra option, never erased |

### Review focus
1. A card with no stats: start screen, Sheet tab and saved values unchanged.
2. The AI (tracker, its own INFO block, or fight EXP) tries to change a locked field: nothing changes, no "+EXP" line.
3. A persona or older game holds a value outside the list: it survives opening and saving the form.
4. "Let the story ask me": a sheet read from the chat with a 0 still gets the lock.
5. A zero rule or stat that names something the sheet has no field for: ignored, no error.

### Task 1: choices from the stats
**Files:** `backend/app/cardstats.py`, `backend/app/statusbook.py` (`start_sheet`), `backend/app/main.py`
(start-sheet endpoint takes `?start=<id>`; `status_form` of the conversation), new `backend/tests/test_sheet_select.py`.

**Produces**
- `cardstats.form(groups: list, card_stats: dict, start_name: str = "") -> list`: copies the `sheet_form` groups and adds
  to matched fields `options: list[str]` and `default: str`, or `parts: [{name, options}]` for a group field. A stat
  whose `starts` is not empty and lacks `start_name` is left out. Start names come from `routes.starts_of(data)`.
- `cardstats.zero_effects(card_stats, groups, start_name="") -> list[{when, force: {field: value}, drop: [{field, stat}]}]`
  (it takes the sheet's groups, which say which fields have an EXP bar):
  `when` is the field that triggers at "0"; `force` holds whole field values; `drop` holds parts removed from a group field.
- `start_sheet(data, start_id="")` returns `{groups, rules, zero}`.

**Tests first**
- `test_no_stats_leaves_the_form_alone`: `form(groups, {}) == groups`; `zero == []`.
- `test_a_matched_field_gets_its_list`: number 1 to 10 gives `["1", …, "10"]`; ladder gives its rungs.
- `test_stats_without_a_field_go_into_the_group_field`: `Tier` gets two `parts`; stats with their own field are not repeated.
- `test_a_zero_rule_offers_zero_and_says_what_it_forces`: `"0" in options`;
  `force == {"Magic": "0", "Martial": "20", "Mana": "D- [0/100]"}`; `drop == [{"field": "Tier", "stat": "Magic tier"}]`.
- `test_a_stat_of_another_start_is_left_out`, `test_a_rule_without_a_field_is_ignored`.

### Task 2: locks that hold in play
**Files:** `cardstats.py`, `state.py` (keep and clean `sheet_locks`), `statusbook.py` (`harvest`, `apply_changes`),
`fights.py` (`_pay` and its two callers), `conversations.py` (`create`), `main.py` (`save_card_status`),
`engine.py` (after the chat-sheet read, the harvest of the AI's block, and the tracker), the new test file.

**Produces**
- `cardstats.enforce(scenario: dict, state: dict) -> None`: recomputes `state["sheet_locks"]` and `sheet_drops`
  (`{field: forced value}`) from `state["card_status"]`, writes the forced values and removes dropped parts.
- `harvest`, `apply_changes` and `_pay` leave any field in `state["sheet_locks"]` alone and report no line for it.
- The card's stats are read from the game's card snapshot (`scenario["card_stats"]`), the fields from its template.

**Tests first**
- `test_a_zero_sets_and_locks_at_creation` (through `make_services()`): Martial "20", Mana "D- [0/100]", no Magic tier.
- `test_the_tracker_cannot_change_a_locked_field`: `apply_changes` with `Mana = C [50/100]` returns `[]`.
- `test_the_ais_block_cannot_change_a_locked_field` (`harvest`).
- `test_a_locked_bar_earns_no_exp`: `pay_events` and `finish` pay the unlocked stat only.
- `test_editing_the_zero_away_lifts_the_lock`.
- `test_a_chat_sheet_with_a_zero_is_locked_too`.
- `test_locks_survive_save_and_load`; `test_a_card_without_stats_has_no_locks`.

### Task 3: the lists on screen
**Files:** `frontend/src/components/CardSheetForm.jsx`, `SetupView.jsx` (ask the sheet again when the start changes,
keeping what was picked), `SidePanel.jsx`, `api.js` (`startSheet(id, start)`), `helpTexts.js`, `i18n/pt-BR.json`,
`README.md`, `CHANGELOG.md`, and the "Stored and edited only" notes in `cardstats.py` and `CardStatsEditor.jsx`.

**Behaviour:** `CardSheetForm` takes `zero`; a field with `options` is a `<select>`, one with `parts` is one `<select>`
per part, a progress field keeps its EXP box. While a `when` field is "0", forced fields show the forced value and are
disabled, and dropped parts are disabled at "none". `startValues` uses `default` only where the card gives no value.

**Check:** `node check-names.mjs` and `npm run build` in `frontend/`; then in the app, open Lumencia's start screen,
pick, set Magic to 0 with a zero rule added, and save and load a persona. Start games only on a copy of the data.

### Owner, in the card editor (card data, not code)
Lumencia has **no zero rules saved**, so none apply until you add them, e.g. "If Magic is 0, Martial becomes 20,
locked: Magic tier, Mana" and "If Martial is 0, Magic becomes 20, locked: Sword, Body". It also has `Divinity tier`
and `Unholy` ladders: they would appear under `Tier`; remove them if Divinity should have no tier.

### Done when
- Lumencia's start screen picks attributes, grades and tiers from lists; a card without stats looks as before.
- With a zero rule, the zero side stays locked through creation, tracker turns and fights.
