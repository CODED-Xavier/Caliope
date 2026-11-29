# M6: levels decide what you can do (design)

Status: approved. Piece 1 is built; its stats live in their own field, `card_stats` (app/cardstats.py), so play does not
see them, instead of the `systems` list named in the build plan. Pieces 2 and 3 are not built.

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
