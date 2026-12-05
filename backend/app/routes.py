"""Starts (routes) of a card: the same world entered in different ways.

A card always has its default start (its opening message). Imported cards may bring alternate openings, and
the card editor can add full starts: their own opening, a framing of the world for this route (sent to the
Aedo every turn), the characters the route focuses on (known from the start; everyone else is met in the
story), and fixed scenes the Aedo follows in order, one per reply, adapting them to what the player does.
"""
from __future__ import annotations

import hashlib
import re

from . import canon
from .util import estimate_tokens, truncate

MAX_STARTS = 8
MAX_SCENES = 6
BEAT_TOKENS = 120  # only this much of a scene reaches the prompt each reply


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")[:40]


MAX_SUGGESTIONS = 4


def _extras(s: dict) -> dict:
    """A start's Play Guide, suggested first replies and starting sheet values (app/cardextras.py)."""
    suggestions = s.get("suggestions") if isinstance(s.get("suggestions"), list) else []
    values = s.get("values") if isinstance(s.get("values"), dict) else {}
    out = {
        "guide": truncate(str(s.get("guide") or "").strip(), 1000),
        "suggestions": [truncate(str(x).strip(), 600) for x in suggestions if str(x).strip()][:MAX_SUGGESTIONS],
        "values": {str(k).strip()[:60]: truncate(str(v).strip(), 160) for k, v in list(values.items())[:40]
                   if str(k).strip() and str(v).strip()},
    }
    out = {k: v for k, v in out.items() if v}
    hour = _hour(s.get("hour"))
    if hour is not None:  # midnight is 0: kept even though it is "empty"
        out["hour"] = hour
    return out


def _hour(raw) -> int | None:
    """The hour of the story a start begins at, 0 to 23 (app/worldtime.py), or None for the calendar's own."""
    if isinstance(raw, bool) or not re.fullmatch(r"\s*\d{1,2}\s*", str(raw)):
        return None
    return int(raw) if int(raw) < 24 else None


def normalize_starts(raw) -> list[dict]:
    out, seen = [], set()
    for s in raw if isinstance(raw, list) else []:
        if not isinstance(s, dict) or not str(s.get("name", "")).strip():
            continue
        sid = _slug(s.get("id") or s.get("name")) or f"start-{len(out) + 1}"
        if sid == "default" or sid.startswith("alt-"):  # names the app uses for the card's own openings
            sid = f"start-{sid}"
        while sid in seen:
            sid += "-x"
        seen.add(sid)
        out.append({
            "id": sid,
            "name": truncate(str(s["name"]).strip(), 60),
            "description": truncate(str(s.get("description", "")).strip(), 300),
            "opening": str(s.get("opening", ""))[:8000],
            "setting": str(s.get("setting", ""))[:4000],
            "focus": [truncate(str(n).strip(), 60) for n in (s.get("focus") or []) if str(n).strip()][:30]
            if isinstance(s.get("focus"), list) else [],
            "scenes": [str(x)[:4000] for x in (s.get("scenes") or []) if str(x).strip()][:MAX_SCENES]
            if isinstance(s.get("scenes"), list) else [],
            **_extras(s),
        })
        if len(out) == MAX_STARTS:
            break
    return out


def normalize_default(raw) -> dict:
    """The card's default start can have its own name, framing, characters and fixed scenes too (its opening is the
    card's opening message)."""
    raw = raw if isinstance(raw, dict) else {}
    one = normalize_starts([{**raw, "name": raw.get("name") or "Default start", "id": "x"}])[0]
    return {**{k: one[k] for k in ("name", "description", "setting", "focus", "scenes")}, **_extras(one)}


def starts_of(data: dict) -> list[dict]:
    """Every way to begin this card: the default opening, alternate openings, then the card's own starts."""
    ds = normalize_default(data.get("default_start"))
    out = [{"id": "default", "name": ds["name"], "description": ds["description"] or "The card's own opening.",
            "opening": data.get("opening_message", ""), "setting": ds["setting"], "focus": ds["focus"], "scenes": ds["scenes"],
            **_extras(ds)}]
    for i, text in enumerate(data.get("alternate_openings") or []):
        first = re.sub(r"[*_#>\[\]!()]", "", str(text)).strip().split("\n")[0]
        out.append({"id": f"alt-{i + 1}", "name": f"Alternate opening {i + 1}", "description": truncate(first, 140),
                    "opening": text, "setting": "", "focus": [], "scenes": []})
    out += data.get("starts") or []
    return out


def resolve(data: dict, start_id: str | None) -> dict | None:
    """The chosen start, or None for a default start that is only the card's opening."""
    if not start_id or start_id == "default":
        first = starts_of(data)[0]
        return first if (first["setting"] or first["scenes"] or first["focus"] or "hour" in first) else None
    for s in starts_of(data):
        if s["id"] == start_id:
            return s
    raise ValueError(f"This card has no start called '{start_id}'.")


def route_section(route: dict | None) -> str:
    if not route or not route.get("setting"):
        return ""
    return f"## This story's route: {route['name']}\n{route['setting'].strip()}"


# ------------------------------------------------------------------ branches: chosen by code, never by the model
# In a scene's text, each marker on its own line:
#   [if FIELD: word | word]  [if not FIELD: word]  [else]  [end]
#   [one of]  one option per line, each may start with its own [if ...]  [end]
#   ---  a beat ends here
# FIELD is a field of the player's sheet ("Affiliation", "class", "Origin"...), several split by commas, or "any".
# "rel NAME" is how that character feels about the player (-100..+100): "[if rel Odile: >=50]".
_IF = r"\[if( not)? ([^:\]\n]+):([^\]\n]+)\]"
_BLOCK = re.compile(rf"^(?:{_IF}|\[(else|one of|end)\])$", re.I)
_INLINE = re.compile(rf"^{_IF}\s*(.+)$", re.I)


def sheet_fields(state: dict) -> dict[str, str]:
    """Everything the player's sheet says, by lower-case field name."""
    player = state.get("player") or {}
    out = {k: player.get(k) for k in ("name", "race", "class", "background", "description", "traits")}
    out["skills"] = ", ".join(str(x) for x in player.get("skills") or [])
    out.update(state.get("card_status") or {})
    out.update((state.get("systems") or {}).get("values") or {})
    out["date"] = state.get("date_label")  # "[if date: Monday]", "[if date: morning]" with the app's calendar
    return {str(k).strip().lower(): str(v) for k, v in out.items() if v not in (None, "")}


_COMPARE = re.compile(r"^\s*(>=|<=)\s*(\d+)\s*$")  # "[if Bond Resonance: >=60]"


def _holds(negated, names: str, words: str, fields: dict) -> bool:
    asked = [n.strip().lower() for n in names.split(",")]
    compare = _COMPARE.match(words)
    if compare:
        number = re.search(r"-?\d+", fields.get(asked[0], ""))
        least = compare[1] == ">="
        found = bool(number) and (int(number[0]) >= int(compare[2]) if least else int(number[0]) <= int(compare[2]))
        return found != bool(negated)
    values = " \n ".join(fields.values() if "any" in asked else (fields.get(n, "") for n in asked))
    found = any(re.search(rf"\b{re.escape(w.strip())}", values, re.I) for w in words.split("|") if w.strip())
    return found != bool(negated)


def holds(condition: str, state: dict) -> bool:
    """A condition kept as card data, "FIELD: word | word" or "not FIELD: word". One that cannot be read holds."""
    m = re.match(r"^\s*(not )?\s*([^:]+):(.+)$", str(condition or ""), re.I)
    return not m or _holds(m[1], m[2], m[3], sheet_fields(state))


def _choose(options: list[str], fields: dict) -> str:
    """One option: those whose condition fits the sheet first, else the unconditional ones. The same every turn."""
    fitting, free = [], []
    for line in options:
        m = _INLINE.match(line)
        if not m:
            free.append(line)
        elif _holds(m[1], m[2], m[3], fields):
            fitting.append(m[4])
    pool = fitting or free
    if not pool:
        return ""
    seed = hashlib.sha1((fields.get("name", "") + "\n".join(options)).encode("utf-8")).digest()
    return pool[int.from_bytes(seed[:4], "big") % len(pool)]


def branch(text: str, state: dict, npcs: list[dict] = ()) -> str:
    """The scene as this player gets it: conditions resolved against the sheet, one option of each list."""
    fields = sheet_fields(state)
    by = {n["name"]: n for n in npcs}
    for name, forms in canon.name_forms(list(by)).items():
        for form in forms:
            fields[f"rel {form}".lower()] = str(int(by[name].get("relationship") or 0))
    out: list[str] = []
    stack: list[list[bool]] = []  # [this part is shown, some part of this block was shown]
    options: list[str] | None = None

    def take(line: str) -> None:
        if all(frame[0] for frame in stack):
            out.append(line)

    for line in str(text or "").replace("\r\n", "\n").split("\n"):
        bare = line.strip()
        m = _BLOCK.match(bare)
        if options is not None:
            if bare.lower() == "[end]":
                take(_choose(options, fields))
                options = None
            elif bare:
                options.append(bare)
        elif not m:
            take(line)
        elif m[4] is None:  # [if ...]
            ok = _holds(m[1], m[2], m[3], fields)
            stack.append([ok, ok])
        elif m[4].lower() == "one of":
            options = []
        elif m[4].lower() == "else" and stack:
            stack[-1] = [not stack[-1][1], True]
        elif m[4].lower() == "end" and stack:
            stack.pop()
    if options:  # a list never closed
        take(_choose(options, fields))
    return "\n".join(out).strip()


def _without_known(text: str, known: str) -> str:
    """Drop long sentences the card's description already says word for word (they are in the prompt anyway)."""
    if not known:
        return text
    flat = " ".join(known.split())
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        if len(sentence) >= 60 and " ".join(sentence.split()) in flat:
            text = text.replace(sentence, "")
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def beats(text: str) -> list[str]:
    """The scene in short steps: at each "---" line, and wherever it would pass BEAT_TOKENS."""
    out: list[str] = []
    for part in re.split(r"(?m)^\s*---+\s*$", text or ""):
        current = ""
        for piece in re.split(r"(\n+|(?<=[.!?])[ \t]+)", part.strip()):
            if current.strip() and piece.strip() and estimate_tokens(current + piece) > BEAT_TOKENS:
                out.append(current.strip())
                current = ""
            current += piece or ""
        if current.strip():
            out.append(current.strip())
    return out


def _position(route: dict | None, state: dict, known: str = "") -> tuple[int, int, list[str]]:
    """(scene, beat, that scene's beats) the story is at, skipping scenes with nothing for this sheet."""
    scenes = (route or {}).get("scenes") or []
    script = state.get("script") or {}
    scene, beat = int(script.get("next", 0)), int(script.get("beat", 0))
    while scene < len(scenes):
        parts = beats(_without_known(branch(scenes[scene], state), known))
        if beat < len(parts):
            return scene, beat, parts
        scene, beat = scene + 1, 0
    return len(scenes), 0, []


def planned_scene(route: dict | None, state: dict, known: str = "") -> str:
    """The current beat of the route's fixed scenes for the Aedo, or ''."""
    _, beat, parts = _position(route, state, known)
    if not parts:
        return ""
    which = f", part {beat + 1} of {len(parts)}" if len(parts) > 1 else ""
    return (f"## Planned scene{which} (write only this now, then stop for the player; keep its events, people and lines, "
            f"but adapt it to what the player just did; do not mention that it was planned)\n{parts[beat]}")


def advance(state: dict, route: dict | None, known: str = "") -> bool:
    """Move to the next beat after a reply. True when something changed."""
    scene, beat, parts = _position(route, state, known)
    if not parts:
        return False
    state["script"] = {"next": scene, "beat": beat + 1} if beat + 1 < len(parts) else {"next": scene + 1}
    return True
