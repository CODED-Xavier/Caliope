"""What a card's stats and levels do in play, beyond the sheet's lists (app/cardstats.py).

Changes: a stat marked "changes in play" moves by the card's small, medium or big step. The AI only names the stat,
the direction and the size, from lists; the amount is added here (never a number from the model).
"""
from __future__ import annotations

import re

from . import cardstats, signals, statusbook
from .util import as_int, truncate

SIZES = tuple(cardstats.SIZES)
DIRECTIONS = ("up", "down")
_BAR = statusbook.PROGRESS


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
