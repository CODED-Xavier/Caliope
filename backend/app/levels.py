"""What a card's stats and levels do in play, beyond the sheet's lists (app/cardstats.py).

Changes: a stat marked "changes in play" moves by the card's small, medium or big step. The AI only names the stat,
the direction and the size, from lists; the amount is added here (never a number from the model).

Unlocks: what the player's current level of a stat allows, as the card wrote it. The model is told only when the
message is about that stat; reaching a new level shows it under the reply.

Out of reach (outside fights, in the Challenging and Dice styles): attempting something of a tier above your own
fails. Code decides it before the reply; the AI only narrates the failure.
"""
from __future__ import annotations

import re

from . import cardstats, combat, signals, statusbook
from .util import as_int, truncate
from .writing import is_gm_message, strip_thoughts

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


def _for(state: dict, text: str) -> str:
    return text.replace("{{user}}", (state.get("player") or {}).get("name") or "the player")


def unlocks_block(scenario: dict, state: dict, text: str) -> str:
    """For the GM notes: what the player's levels allow, for the stats this message is about ('' when none)."""
    lines = [f"- {stat['name']} {value}: {truncate(' '.join(_for(state, lv['unlocks']).split()), 200)}"
             for stat, value, _, lv in _reached(scenario, state) if _about(stat, text or "")][:MOST]
    return "\n".join(["## What the player's levels allow (follow it)", *lines]) if lines else ""


def unlocked(scenario: dict, before: dict, after: dict) -> list[str]:
    """The lines to show when a turn took a stat to a higher level."""
    old = {stat["name"]: i for stat, _, i, _ in _reached(scenario, before)}
    values = combat.player_values(cardstats.normalize(scenario.get("card_stats")), before)
    return [f"Unlocked ({stat['name']} {value}): {_for(after, lv['unlocks'])}" for stat, value, i, lv in _reached(scenario, after)
            if stat["name"] in values and i > old.get(stat["name"], -1)]


# ------------------------------------------------------------------ out of reach
_VERBS = (r"cast|use|perform|unleash|invoke|conjure|channel|attempt|try|execute",
          r"conjuro|lan[çc]o|uso|invoco|executo|libero|tento")
# "I cast…", "I try to cast…", "*casts…*" at the start of a sentence; "Eu conjuro…"
_DO = re.compile(rf"(?:^|[,;:*]\s*|\b(?:i|and|then)\s+)(?:\w+ly\s+)?(?:{_VERBS[0]})(?:s|es)?(?![\w-])|"
                 rf"(?<![\w-])(?:{_VERBS[1]})(?![\w-])", re.I)
_NOT_NOW = re.compile(r"n't\b|\b(?:not|never|if|would|could|might|may|should|can|não|nunca|nem|se eu|posso|poderia)\b", re.I)
_NUMBERED = re.compile(r"(\d{1,2})[\s-]*(?:st|nd|rd|th)?[\s-]*([^\W\d_]{3,})")
_OTHER_WORDS = {"circle": r"circle|c[íi]rculo"}  # the same step said in Portuguese


def _says(rung: str, sentence: str, named: bool) -> bool:
    """The sentence names this step. A numbered one ("4-Circle", "4th circle") stands by itself; a plain word
    ("Expert") only counts when the sentence also names the stat."""
    m = _NUMBERED.fullmatch(rung.strip())
    if m:
        number, word = m[1], _OTHER_WORDS.get(m[2].lower(), re.escape(m[2]))
        return bool(re.search(rf"(?<![\w-]){number}(?:st|nd|rd|th|º|°|o)?[\s-]*(?:{word})(?!\w)|"
                              rf"(?<!\w)(?:{word})\s+{number}(?![\w-])", sentence, re.I))
    return named and bool(combat._rung_in([rung], sentence))


def _own_step(stat: dict, state: dict, values: dict) -> int | None:
    """Where the player is on this ladder: -1 for none, None when the sheet does not say."""
    value = values.get(stat["name"])
    if value:
        return stat["rungs"].index(value)
    sheet = {str(k).lower(): str(v).strip() for k, v in (state.get("card_status") or {}).items()}
    dropped = any(stat["name"] in d.get("names", []) for d in (state.get("sheet_drops") or {}).values())
    return -1 if dropped or sheet.get(stat["name"].lower()) or sheet.get(stat["group"].lower()) else None


def out_of_reach(scenario: dict, state: dict, text: str) -> dict | None:
    """{stat, wanted, have} when this message attempts a tier above the player's own; None otherwise. Only with a
    measured combat style, outside a fight, and never against an [Override: …]."""
    stats = cardstats.normalize(scenario.get("card_stats"))
    if (not stats or not combat.active(scenario, state) or (state.get("fight") or {}).get("active")
            or is_gm_message(text) or combat._OVERRIDE.search(text or "")):
        return None
    ladders = [s for s in cardstats._used(stats, cardstats.start_name(scenario)).values()
               if s["kind"] == "ladder" and s["rungs"] and not combat._is_grades(s)]
    values = combat.player_values(stats, state)
    spoken = re.sub(r"\"[^\"\n]*\"|“[^”\n]*”", " ", strip_thoughts(text or ""))
    for sentence in re.findall(r"[^.!?\n]+[.!?]*", spoken):
        sentence = sentence.replace("*", " ").strip()
        if sentence.endswith("?") or _NOT_NOW.search(sentence) or not _DO.search(sentence):
            continue
        for stat in ladders:
            have = _own_step(stat, state, values)
            if have is None:
                continue
            named = any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", sentence, re.I)
                        for w in (stat["name"], stat["group"]) if w and w.lower() != "tier")
            asked = [i for i, rung in enumerate(stat["rungs"]) if _says(rung, sentence, named)]
            if asked and min(asked) > have:
                return {"stat": stat["name"], "wanted": stat["rungs"][max(asked)],
                        "have": stat["rungs"][have] if have >= 0 else "none"}
    return None


def reach_block(scenario: dict, state: dict, text: str) -> str:
    hit = out_of_reach(scenario, state, text)
    return ("## Out of reach (decided by the app: follow it, never quote it)\n"
            f"The player attempts {hit['wanted']} ({hit['stat']}), but their {hit['stat']} is {hit['have']}. It does NOT "
            "work, in any form: narrate the attempt failing.") if hit else ""


def reach_lines(scenario: dict, state: dict, text: str) -> list[str]:
    hit = out_of_reach(scenario, state, text)
    return [f"⛔ Out of reach: {hit['wanted']} (your {hit['stat']}: {hit['have']})"] if hit else []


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


_NAMED_TWICE = re.compile(r"^(.*?)\s*\(([^)]+)\)\s*$")  # "Strength (STR)": either writing counts
_PLAIN = set("user players increase increases increased decrease decreases decreased through without against between "
             "other others their there these those about after before which while where when from with into that this "
             "like they them when acts treats shows takes suffers neglects does down back over only".split())


def _names(stat: dict) -> list[str]:
    m = _NAMED_TWICE.match(stat["name"])
    return [stat["name"], *(x for x in (m.groups() if m else ()) if x.strip())]


def _stems(text: str) -> set[str]:
    words = re.findall(r"[^\W\d_]{4,}", re.sub(r"\{\{\w+\}\}", " ", text or "").lower())
    return {w[:4] for w in words if w not in _PLAIN}


def concerned(stats: list[dict], exchanges: list[tuple[str, str]], player: str = "") -> list[dict]:
    """The stats this exchange is about: named about the player, or the player's own message does something the card
    says moves that stat and no other ("I go sparring"). Only these are asked about: given the whole list, the
    model invents changes."""
    text = signals._about_you(exchanges, player)
    did = _stems("\n".join(user for user, _ in exchanges))
    own = {s["name"]: _stems(s.get("description")) for s in stats}
    out = []
    for s in stats:
        others = set().union(*(v for k, v in own.items() if k != s["name"]))
        if (any(re.search(rf"(?<!\w){re.escape(n)}(?!\w)", text, re.I) for n in _names(s))
                or did & (own[s["name"]] - others)):
            out.append(s)
    return out


def mentioned(stats: list[dict], exchanges: list[tuple[str, str]], player: str = "") -> bool:
    """Whether any of these stats is worth a question this time."""
    return bool(concerned(stats, exchanges, player))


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


_HARM = re.compile(r"\b(?:injur\w*|wound\w*|hurt\w*|poison\w*|cripple\w*|curse\w*|exhaust\w*|drain\w*|weaken\w*|sick\w*|"
                   r"maim\w*|broke\w*|break\w*|fractur\w*|sprain\w*|paraly\w*|numb\w*|bleed\w*|disease\w*|"
                   r"ferid\w*|machuc\w*|envenen\w*|maldi\w*|fraco|fraqueza|doente|quebr\w*)", re.I)


def apply(scenario: dict, state: dict, reports: list, fight_rules: dict | None = None, day: int | None = None,
          exchanges: list[tuple[str, str]] | None = None) -> list[str]:
    """Add the card's step for each change the model named; the lines to show. Once per stat and direction per story
    day (`day` None: no calendar, so once per call). A drop needs a sign of harm in the exchange (`exchanges` given):
    the small model otherwise invents losses on quiet scenes."""
    harmed = exchanges is None or any(_HARM.search(f"{u} {a}") for u, a in exchanges)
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
        if direction == "down" and not harmed:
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
