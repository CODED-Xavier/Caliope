"""What a card's stats and levels do in play, beyond the sheet's lists (app/cardstats.py).

Changes: a stat marked "changes in play" moves by the card's small, medium or big step. The AI only names the stat,
the direction and the size, from lists; the amount is added here (never a number from the model).

Unlocks: what the player's current level of a stat allows, as the card wrote it. The model is told only when the
message is about that stat; reaching a new level shows it under the reply.
"""
from __future__ import annotations

import re

from . import cardstats, combat, signals, statusbook
from .util import as_int, truncate

SIZES = tuple(cardstats.SIZES)
DIRECTIONS = ("up", "down")
_BAR = statusbook.PROGRESS
MOST = 3  # levels told to the model in one turn
_MAGICAL = re.compile(r"magic|circle|mana|arcane|ether|spell|magia|c[íi]rculo|arcan", re.I)


def level_of(stat: dict, value: str) -> tuple[int, dict | None]:
    """(position, level) of the card's level this value is in ((-1, None) when the card wrote none for it)."""
    def at(x) -> int | None:
        if stat["kind"] == "number":
            m = re.search(r"-?\d+", str(x))
            return int(m.group(0)) if m else None
        return next((i for i, r in enumerate(stat["rungs"]) if r.lower() == str(x).lower()), None)

    here = at(value)
    for i, lv in enumerate(stat.get("levels", [])):
        low = at(lv["from"] or lv["name"])
        high = at(lv["to"]) if lv["to"] else low
        if here is not None and low is not None and high is not None and low <= here <= high:
            return i, lv
    return -1, None


def _reached(scenario: dict, state: dict) -> list[tuple[dict, str, int, dict]]:
    """(stat, the player's value, position, level) for every stat whose current level says what it unlocks."""
    stats = cardstats.normalize(scenario.get("card_stats"))
    if not stats:
        return []
    values = combat.player_values(stats, state)
    out = []
    for stat in cardstats._used(stats, cardstats.start_name(scenario)).values():
        value = values.get(stat["name"])
        if value:
            i, lv = level_of(stat, value)
            if lv and lv["unlocks"]:
                out.append((stat, value, i, lv))
    return out


def _about(stat: dict, text: str) -> bool:
    """The message is about this stat: its name or group is written, or it is about magic and so is the stat."""
    words = [w for w in (stat["name"], stat["group"]) if w and w.lower() != "tier"]
    if any(re.search(rf"(?<!\w){re.escape(w)}", text, re.I) for w in words):
        return True
    return bool(combat._MAGIC.search(text) and any(_MAGICAL.search(x) for x in [stat["name"], *stat.get("rungs", [])]))


def unlocks_block(scenario: dict, state: dict, text: str) -> str:
    """For the GM notes: what the player's levels allow, for the stats this message is about ('' when none)."""
    lines = [f"- {stat['name']} {value}: {truncate(' '.join(lv['unlocks'].split()), 200)}"
             for stat, value, _, lv in _reached(scenario, state) if _about(stat, text or "")][:MOST]
    return "\n".join(["## What the player's levels allow (follow it)", *lines]) if lines else ""


def unlocked(scenario: dict, before: dict, after: dict) -> list[str]:
    """The lines to show when a turn took a stat to a higher level."""
    old = {stat["name"]: i for stat, _, i, _ in _reached(scenario, before)}
    values = combat.player_values(cardstats.normalize(scenario.get("card_stats")), before)
    return [f"Unlocked ({stat['name']} {value}): {lv['unlocks']}" for stat, value, i, lv in _reached(scenario, after)
            if stat["name"] in values and i > old.get(stat["name"], -1)]


def growing(scenario: dict, state: dict, fight_rules: dict | None = None) -> list[dict]:
    """The stats that can change now: marked on the card, with a value on this sheet that can move (a number, or a
    'Grade [EXP/100]' bar), not locked, and not already paid by the card's Fight EXP rules. Each gets its `field`."""
    stats = cardstats.normalize(scenario.get("card_stats"))
    if not stats:
        return []
    paid = {s.lower() for s in (fight_rules or {}).get("stats", [])}
    sheet, locked = state.get("card_status") or {}, state.get("sheet_locks") or {}
    fields = {str(k).lower(): str(k) for k in sheet}
    out = []
    for s in cardstats._used(stats, cardstats.start_name(scenario)).values():
        key = fields.get(s["name"].lower())
        if not s["grows"] or not key or key in locked or s["name"].lower() in paid or not any(s["change"].values()):
            continue
        value = str(sheet[key]).strip()
        if (s["kind"] == "number" and re.match(r"-?\d+", value)) or (s["kind"] == "ladder" and _BAR.match(value)):
            out.append({**s, "field": key})
    return out


def mentioned(stats: list[dict], exchanges: list[tuple[str, str]], player: str = "") -> bool:
    """Whether the exchange names one of these stats about the player: only then is it worth a question."""
    text = signals._about_you(exchanges, player)
    return any(re.search(rf"(?<!\w){re.escape(s['name'])}(?!\w)", text, re.I) for s in stats)


def question(stats: list[dict]) -> str:
    """The line the second call reads. The card's own words say when each stat moves."""
    each = "; ".join(s["name"] + (f" ({truncate(' '.join(s['description'].split()), 120)})" if s["description"] else "")
                     for s in stats)
    return ("- stat_changes: a stat of the player that REALLY changed in the exchange: stat, direction (up, down) and "
            f"size (small, medium, big). Never a number; usually []. Stats: {each}.")


def schema(stats: list[dict]) -> dict:
    item = {"type": "object", "properties": {"stat": {"type": "string", "enum": [s["name"] for s in stats]},
                                             "direction": {"type": "string", "enum": list(DIRECTIONS)},
                                             "size": {"type": "string", "enum": list(SIZES)}},
            "required": ["stat", "direction", "size"]}
    return {"type": "array", "items": item, "maxItems": 2}


def _moved(stat: dict, value: str, sign: int, step: int) -> str:
    """The new value. A number stays inside its limits; a bar gains or loses EXP, and a loss never drops a grade."""
    if stat["kind"] == "number":
        old = as_int(re.match(r"-?\d+", value).group(0))
        return str(max(stat["min"], min(stat["max"], old + sign * step)))
    m = _BAR.match(value)
    return statusbook.bump_progress(f"{m['grade']} [{max(0, int(m['x']) + sign * step)}/{m['max']}]")


def apply(scenario: dict, state: dict, reports: list, fight_rules: dict | None = None, day: int | None = None) -> list[str]:
    """Add the card's step for each change the model named; the lines to show. Once per stat and direction per story
    day (`day` None: no calendar, so once per call)."""
    stats = {s["name"].lower(): s for s in growing(scenario, state, fight_rules)}
    log = state.get("grow_log") if isinstance(state.get("grow_log"), dict) else {}
    done = list(log.get("done") or []) if day is not None and log.get("day") == day else []
    sheet = state.get("card_status") or {}
    lines = []
    for r in reports if isinstance(reports, list) else []:
        if not isinstance(r, dict):
            continue
        stat = stats.get(str(r.get("stat") or "").strip().lower())
        direction, size = str(r.get("direction") or "").lower(), str(r.get("size") or "").lower()
        if not stat or direction not in DIRECTIONS or size not in SIZES or f"{stat['name']}:{direction}" in done:
            continue
        sign, step = (1 if direction == "up" else -1), stat["change"][size]
        before = str(sheet[stat["field"]]).strip()
        after = _moved(stat, before, sign, step) if step else before
        if after == before:
            continue
        sheet[stat["field"]] = after
        done.append(f"{stat['name']}:{direction}")
        unit = " EXP" if stat["kind"] == "ladder" else ""
        lines.append(f"{stat['field']} {'+' if sign > 0 else '-'}{step}{unit} → {after}")
    if day is not None:
        state["grow_log"] = {"day": day, "done": done}
    return lines
