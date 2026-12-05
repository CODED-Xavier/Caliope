"""What a card may add to a game, all of it taken from the card's data:

- commands: "/status" typed by the player sends the card's own prompt;
- endings: several ways the story can close, each from a given turn and checked every few turns;
- per start: a Play Guide, suggested first replies and the sheet's starting values (app/routes.py keeps them);
- a cover picture.

Code decides everything countable (which endings may be checked); the model only says whether one has happened.
"""
from __future__ import annotations

import json
import re

from .routes import branch, starts_of
from .util import as_int, truncate
from .worldtime import day_number

RARITIES = ("N", "R", "SR", "SSR")
MOST_COMMANDS = 20
MOST_ENDINGS = 20
CHECK_EVERY = 5  # endings are only looked at on every 5th turn
APP_COMMANDS = ("/roll", "/wait", "/places")  # the app's own: a card cannot take them over
_NAME = re.compile(r"^/[^\W_][\w-]{0,18}$")
_OOC = re.compile(r"^\s*\[\s*OOC\s*:\s*(.*?)\s*\]\s*$", re.I | re.S)
_PICTURE = re.compile(r"^(/api/(cardpics|uploads)/|https://)\S+$")


def _text(value, limit: int) -> str:
    return truncate(str(value or "").strip(), limit)


def picture(url) -> str:
    url = str(url or "").strip()
    return url[:500] if _PICTURE.match(url) else ""


def normalize_commands(raw) -> list[dict]:
    out, seen = [], set(APP_COMMANDS)
    for c in raw if isinstance(raw, list) else []:
        if not isinstance(c, dict):
            continue
        name = "/" + str(c.get("name") or "").strip().lstrip("/").lower()
        prompt, answer = _text(c.get("prompt"), 1000), _text(c.get("answer"), 4000)
        if not _NAME.match(name) or name in seen or not (prompt or answer):
            continue
        seen.add(name)
        out.append({"name": name, "description": _text(c.get("description"), 100), "prompt": prompt,
                    **({"answer": answer} if answer else {})})
        if len(out) == MOST_COMMANDS:
            break
    return out


def _needs(raw) -> list[dict]:
    """Sheet conditions the app checks itself: {"field", "min"} or {"field", "is" | "not"}."""
    out = []
    for n in (raw if isinstance(raw, list) else [])[:12]:
        if not isinstance(n, dict) or not str(n.get("field") or "").strip():
            continue
        rule = {"field": _text(n["field"], 40)}
        if n.get("min") not in (None, ""):
            rule["min"] = as_int(n["min"])
        for key in ("is", "not"):
            if str(n.get(key) or "").strip():
                rule[key] = _text(n[key], 40)
        if len(rule) > 1:
            out.append(rule)
    return out


def _cues(raw) -> list[str]:
    """Words of which at least one must be in the story before the ending is even asked about."""
    return [_text(x, 30).lower() for x in (raw if isinstance(raw, list) else [])[:16] if str(x).strip()]


def normalize_endings(raw) -> list[dict]:
    out, seen = [], set()
    for e in raw if isinstance(raw, list) else []:
        if not isinstance(e, dict):
            continue
        name, condition = _text(e.get("name"), 60), _text(e.get("condition"), 1000)
        if not name or not condition or name.lower() in seen:
            continue
        seen.add(name.lower())
        out.append({"name": name, "condition": condition,
                    "rarity": e.get("rarity") if e.get("rarity") in RARITIES else "N",
                    "from_turn": max(1, as_int(e.get("from_turn"), 10)),
                    "epilogue": _text(e.get("epilogue"), 2000), "hint": _text(e.get("hint"), 80),
                    "picture": picture(e.get("picture")), "needs": _needs(e.get("needs")), "cues": _cues(e.get("cues")),
                    "affinity": max(0, min(100, as_int(e.get("affinity"))))})
        if len(out) == MOST_ENDINGS:
            break
    return out


# ------------------------------------------------------------------ commands
def command(scenario: dict, text: str, player: str = "") -> tuple[str, str] | None:
    """(what the model gets, the command typed) for a message that is one of the card's commands; None otherwise.
    An "[OOC: …]" prompt becomes a question to the Aedo outside the story; any other is the player's own turn.
    Words typed after the command go along."""
    typed = (text or "").strip()
    if not typed.startswith("/"):
        return None
    head, _, rest = typed.partition(" ")
    found = next((c for c in normalize_commands(scenario.get("commands")) if c["name"] == head.lower()), None)
    if not found or not found["prompt"] or found.get("answer"):
        return None
    prompt = found["prompt"].replace("{{user}}", player or "the player").replace("{{char}}", scenario.get("name") or "")
    more = rest.strip()
    ooc = _OOC.match(prompt)
    if ooc:
        return "/" + ooc.group(1) + (f"\nThe player adds: {more}" if more else ""), typed
    return prompt + (f"\n{more}" if more else ""), typed


def answered(scenario: dict, text: str) -> tuple[dict, str] | None:
    """(the command, what was typed) when it is one the app answers by itself, without the AI."""
    typed = (text or "").strip()
    head = typed.partition(" ")[0].lower()
    found = next((c for c in normalize_commands(scenario.get("commands")) if c["name"] == head and c.get("answer")), None)
    return (found, typed) if found else None


def answer_text(scenario: dict, state: dict, command_: dict, filled: dict[str, str]) -> str:
    """The card's own answer, with the sheet's conditions resolved and {sheet}, {date}… filled by the app."""
    text = branch(command_["answer"], state)
    for key, value in filled.items():
        text = text.replace("{" + key + "}", value)
    return text.replace("{{user}}", (state.get("player") or {}).get("name") or "you").strip()


# ------------------------------------------------------------------ the card's text for this sheet
_MARKED = re.compile(r"^\s*\[(?:if |one of\])", re.I | re.M)


def for_sheet(card: dict, state: dict, npcs: list[dict] = ()) -> dict:
    """The card as this sheet reads it: "[if FIELD: word] … [end]" blocks in the lorebook and the card's
    instructions are resolved by code, so the model only gets what applies now (app/routes.py).
    `npcs`: this game's characters, for "[if rel Name: >=50]"; without them no such block opens."""
    info, book = card.get("information") or {}, card.get("lorebook") or {}
    entries = book.get("entries") or []
    texts = [str(info.get("system_prompt") or ""), *(str(e.get("content") or "") for e in entries)]
    if not any(_MARKED.search(t) for t in texts):
        return card
    kept = []
    for e in entries:
        content = str(e.get("content") or "")
        if _MARKED.search(content):
            e = {**e, "content": branch(content, state, npcs)}
        if e.get("content"):
            kept.append(e)
    system = str(info.get("system_prompt") or "")
    if _MARKED.search(system):
        info = {**info, "system_prompt": branch(system, state, npcs)}
    return {**card, "information": info, "lorebook": {**book, "entries": kept}}


# ------------------------------------------------------------------ fields that change once
def _turns(raw) -> dict:
    """{"to", "day", "words": [...], "player": [...], "near": [...], "else", "note"}: the app itself changes the field,
    on that story day or after it. "player": things the player's own message does that bring it on; the new value is
    then decided before the reply is written and "note" ({value}, {field}, {player}) tells the model. "to" may list
    values ("Red|Blue"): the one told next to one of the "near" words is taken, else one of "else" (default: any of
    them) by the game's own seed."""
    if not isinstance(raw, dict) or not str(raw.get("to") or "").strip() or as_int(raw.get("day")) < 1:
        return {}
    return {"to": _text(raw["to"], 200), "day": as_int(raw["day"]), "words": _cues(raw.get("words")),
            "player": _cues(raw.get("player")), "near": _cues(raw.get("near")), "else": _text(raw.get("else"), 200),
            **({"note": _text(raw["note"], 400)} if str(raw.get("note") or "").strip() else {}),
            **({"also": {_text(k, 60): _cues(v) for k, v in list(raw["also"].items())[:24]}}
               if isinstance(raw.get("also"), dict) else {})}


# a sentence with one of these only talks about doing it: refused, wished, planned or asked
_NOT_DONE = re.compile(r"n['’]t\b|\?|(?<!\w)(?:not|never|no|want|wants|wanna|would|will|could|should|can|may|might|if|"
                       r"before|almost|try|tries|about to|going to|refuse|without|"
                       r"não|nao|nunca|quero|queria|vou|iria|posso|poderia|se|antes|quase|tento|sem)(?!\w)|['’]ll\b")
_SPOKEN = re.compile(r"\"[^\"]*\"|“[^”]*”|«[^»]*»")


def _did(turns: dict, said: str) -> bool:
    """The player's message does it: outside quotes, one sentence with one of the "player" phrases (and one of the
    "near" words, when the card lists any) that nothing in it takes back."""
    for sentence in re.split(r"(?<=[.!?…])\s+|\n+", _SPOKEN.sub(" ", (said or "").lower())):
        if _said(turns["player"], sentence) and (not turns["near"] or _said(turns["near"], sentence)) \
                and not _NOT_DONE.search(sentence):
            return True
    return False


def _value(turns: dict, texts: list[str], seed: int) -> str:
    """The new value: "to" itself, or the one of its "a|b|c" the first of `texts` to tell one does."""
    options = [x.strip() for x in turns["to"].split("|") if x.strip()]
    if len(options) == 1:
        return options[0]
    near = "|".join(re.escape(w) for w in turns["near"])
    gap = r"(?:[\s-]+[\w'-]+){0,2}?[\s-]+"  # at most two words between the value and the thing it describes
    for text in texts:
        told = {}
        for option in options:
            words = [option.lower(), *(turns.get("also") or {}).get(option, [])]  # "obsidian" tells Black
            o = "(?:" + "|".join(re.escape(w.lower()) for w in words) + ")"
            pattern = rf"(?<!\w){o}{gap}(?:{near})|(?<!\w)(?:{near})\w*{gap}{o}(?!\w)" if near else rf"(?<!\w){o}(?!\w)"
            told[option] = len(re.findall(pattern, text))
        best = max(options, key=told.get)
        if told[best]:
            return best
    spare = [x.strip() for x in turns["else"].split("|") if x.strip()] or options
    return spare[seed % len(spare)]


def normalize_field_rules(raw) -> list[dict]:
    """{"field", "start", "cues": [...], "min": {other field: number}, "turns": {...}}: a field that leaves `start`
    once. With "turns" only the app changes it (turn_fields), never the model."""
    out = []
    for r in raw if isinstance(raw, list) else []:
        if not isinstance(r, dict) or not str(r.get("field") or "").strip() or not str(r.get("start") or "").strip():
            continue
        least = r.get("min") if isinstance(r.get("min"), dict) else {}
        turns = _turns(r.get("turns"))
        out.append({"field": _text(r["field"], 60), "start": _text(r["start"], 60), "cues": _cues(r.get("cues")),
                    "min": {_text(k, 60): as_int(v) for k, v in list(least.items())[:12]},
                    **({"turns": turns} if turns else {})})
        if len(out) == 8:
            break
    return out


def settled(rule: dict, sheet: dict) -> bool:
    value = str(sheet.get(rule["field"]) or "").strip().lower()
    return bool(value) and value != rule["start"].lower()


def floors(scenario: dict, state: dict) -> None:
    """Once a field has changed, the numbers the card says come with it are at least that much."""
    sheet = state.get("card_status")
    if not sheet:
        return
    for rule in normalize_field_rules(scenario.get("field_rules")):
        if not settled(rule, sheet):
            continue
        for name, least in rule["min"].items():
            number = re.match(r"\s*(-?\d+)\s*$", str(sheet.get(name) or ""))
            if number and int(number[1]) < least:
                sheet[name] = str(least)


def _said(words: list[str], text: str) -> bool:
    return any(re.search(rf"(?<!\w){re.escape(w)}", text) for w in words)


def code_fields(scenario: dict) -> set[str]:
    """Fields only the app may change."""
    return {r["field"] for r in normalize_field_rules(scenario.get("field_rules")) if r.get("turns")}


def _waiting(scenario: dict, state: dict):
    """The rules whose field the app has still to change, each with its sheet."""
    sheet = state.get("card_status") or {}
    for rule in normalize_field_rules(scenario.get("field_rules")):
        if rule.get("turns") and rule["field"] in sheet and not settled(rule, sheet):
            yield rule, sheet


def _seed(state: dict) -> int:
    return int((state.get("clock") or {}).get("seed", 0))


def coming(scenario: dict, state: dict, said: str, before: str = "") -> tuple[dict[str, str], list[str]]:
    """What the player's message is about to change, decided before the reply is written so the story can tell it:
    ({field: new value}, the notes for the model)."""
    values, notes = {}, []
    for rule, _sheet in _waiting(scenario, state):
        turns = rule["turns"]
        if day_number(scenario, state) != turns["day"] or not _did(turns, said):
            continue
        value = values[rule["field"]] = _value(turns, [said.lower(), before.lower()], _seed(state))
        note = turns.get("note") or "In this reply {field} becomes {value}: tell it happening and say it plainly."
        for key, new in (("{value}", value), ("{field}", rule["field"]),
                         ("{player}", str((state.get("player") or {}).get("name") or "the player"))):
            note = note.replace(key, new)
        notes.append(note)
    return values, notes


def turn_fields(scenario: dict, state: dict, reply: str = "", before: str = "", said: str = "",
                decided: dict | None = None) -> list[str]:
    """Change the fields whose moment has come: on their story day once the reply tells it (one of the words) or the
    player's message (`said`) does it, and in any case once that day is over. One way only. `before`: earlier replies,
    where the new value may have been told when this reply does not tell it. `decided`: values `coming` already gave
    the model. Returns what changed."""
    changed = []
    for rule, sheet in list(_waiting(scenario, state)):
        turns, field = rule["turns"], rule["field"]
        day = day_number(scenario, state)
        text = (reply or "").lower()
        if (decided and field in decided) or day > turns["day"] or (
                day == turns["day"] and (_said(turns["words"], text) or _did(turns, said))):
            sheet[field] = (decided or {}).get(field) or _value(turns, [text, said.lower(), before.lower()], _seed(state))
            changed.append(f"{field}: {sheet[field]}")
    return changed


def not_asked(scenario: dict, state: dict, exchanges: list[tuple[str, str]]) -> set[str]:
    """Fields with a rule that the second call must not be asked about now: already changed, or no word of it."""
    text = "\n".join(f"{u}\n{r}" for u, r in exchanges).lower()
    sheet = state.get("card_status") or {}
    return {r["field"] for r in normalize_field_rules(scenario.get("field_rules"))
            if r.get("turns") or settled(r, sheet) or (r["cues"] and not _said(r["cues"], text))}


# ------------------------------------------------------------------ the start's own values
def start_of(data: dict, start_id: str = "") -> dict:
    starts = starts_of(data)
    return next((s for s in starts if s["id"] == (start_id or "default")), starts[0])


def start_values(data: dict, start_id: str = "") -> dict[str, str]:
    return dict(start_of(data, start_id).get("values") or {})


# ------------------------------------------------------------------ endings
def _holds(rule: dict, sheet: dict) -> bool:
    value = str(sheet.get(rule["field"].lower()) or "").strip()
    if "min" in rule:
        number = re.search(r"-?\d+", value)
        if not number or int(number.group(0)) < rule["min"]:
            return False
    if "is" in rule and rule["is"].lower() not in value.lower():
        return False
    if "not" in rule and (not value or rule["not"].lower() in value.lower()):
        return False
    return True


def eligible(scenario: dict, state: dict, turn: int, npcs: list[dict] | None = None, story: str = "") -> list[dict]:
    """The endings worth asking about on this turn, decided by code: the turn, the sheet, how close somebody is
    (`affinity`) and words the story must already hold (`cues`). Nothing unless the turn is a multiple of CHECK_EVERY."""
    if turn <= 0 or turn % CHECK_EVERY:
        return []
    sheet = {str(k).lower(): v for k, v in (state.get("card_status") or {}).items()}
    closest = max((as_int(n.get("relationship")) for n in npcs or []), default=0)
    text = story.lower()
    return [e for e in normalize_endings(scenario.get("endings"))
            if turn >= e["from_turn"] and all(_holds(r, sheet) for r in e["needs"])
            and (not e["affinity"] or closest >= e["affinity"])  # 0 asks for nobody close, even with everyone hostile
            and (not e["cues"] or any(re.search(rf"(?<!\w){re.escape(c)}", text) for c in e["cues"]))]


def judge_messages(ending: dict, player: str, story: str) -> list[dict]:
    """One ending, one yes/no question: a small model asked to pick from a list picks something."""
    who = player or "the player"
    return [
        {"role": "system", "content": "You check one fact about a story. Answer true only if the story says it has "
                                      "ALREADY happened, all of it. If it is only possible, planned or unclear, answer false."},
        {"role": "user", "content": f"Story:\n{story}\n\nThe player's character is {who}.\n"
                                    f"Has this happened? {ending['condition'].replace('{{user}}', who)}\n\n"
                                    'Answer as JSON: {"evidence": "<the sentence of the story that shows it, copied '
                                    'word for word, or empty>", "happened": true or false}'},
    ]


JUDGE_SCHEMA = {"type": "object", "properties": {"evidence": {"type": "string"}, "happened": {"type": "boolean"}},
                "required": ["evidence", "happened"]}


def judged(answer: str, story: str) -> bool:
    """A yes counts only with a quote that really is in the story."""
    m = re.search(r"\{.*\}", answer or "", re.S)
    try:
        found = json.loads(m.group(0))
        if found.get("happened") is not True:
            return False
        words = re.findall(r"\w{3,}", str(found.get("evidence") or "").lower())
    except (AttributeError, ValueError):
        return False
    if len(words) < 3:
        return False
    return any(sum(w in sentence for w in words) >= 0.7 * len(words)
               for sentence in re.split(r"(?<=[.!?])\s+|\n+", story.lower()))


def story_text(summary: str, recent: list[dict]) -> str:
    lines = [f"{'Player' if m['role'] == 'user' else 'Narrator'}: {truncate(' '.join(m['content'].split()), 900)}"
             for m in recent]
    return "\n".join(([summary] if summary else []) + lines)
