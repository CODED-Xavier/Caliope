"""A card's stats and levels (M6 piece 1): what exists in this world and how far it goes.

`scenario["card_stats"] = {"stats": [...], "zero_rules": [...]}`. A stat is a **number** (min, max, default, unit) or a
**ladder** of ordered rungs (D- … SSS+, Beginner … Master). Each has a name, icon, colour, description, how big a
small / medium / big change is, levels (with the prompt of that level and what it unlocks), a group, the value a
character with only a tier is assumed to have, and the starts that use it. A zero rule: "if stat X is 0, stat Y is N
and these stats are locked".

A new game's sheet is filled from these lists (`form`, `zero_effects`); the app's other sheet (app/systems.py) is a
separate thing.
Code reads the clear patterns of a card's text; the AI only fills what is empty and never overwrites.
"""
from __future__ import annotations

import re

from . import routes, statusbook
from .cardextras import floors
from .statusbook import GRADES
from .util import as_int, extract_json, truncate

MAX_STATS, MAX_RUNGS, MAX_LEVELS, MAX_RULES = 30, 40, 12, 6
ICONS = ("❤", "★", "⚔", "🛡", "✨", "🔥", "💧", "⚡", "🍃", "☀", "🌙", "👁", "🧠", "💪", "🏃", "🤝", "👑", "🐉", "💰", "📖")
SIZES = {"small": 2, "medium": 5, "big": 10}
# the card's Combat area (M6 piece 3, app/combat.py)
STYLES = ("free", "challenging", "dice")
AXES = ("strength", "speed", "durability")
COMBAT_LEVELS = ("equal", "advantage", "far", "absolute")
COMBAT_WORDS = ("all_out", "holding_back", "tricks")
LIMIT = 99_999


def _s(v, n: int = 40) -> str:
    return truncate(" ".join(str(v if v is not None else "").split()), n)


def _list(v, n: int = 40, most: int = MAX_RUNGS) -> list[str]:
    """A list, or a comma separated line typed in the editor."""
    items = v.split(",") if isinstance(v, str) else v if isinstance(v, list) else []
    return list(dict.fromkeys(_s(x, n) for x in items if _s(x, n)))[:most]


def _pairs(v) -> dict[str, str]:
    """{"1-Circle": "D"}, or "1-Circle=D, 2-Circle=C" typed in the editor."""
    if isinstance(v, str):
        v = dict(p.split("=", 1) for p in v.split(",") if "=" in p)
    if not isinstance(v, dict):
        return {}
    return {_s(k): _s(x) for k, x in list(v.items())[:MAX_RUNGS] if _s(k) and _s(x)}


def _int(v, default: int) -> int:
    n = as_int(v, default) if v not in (None, "") else default
    return max(-LIMIT, min(LIMIT, n))


def _stat(raw: dict) -> dict:
    kind = "ladder" if raw.get("kind") == "ladder" else "number"
    out: dict = {"name": _s(raw.get("name"), 30), "kind": kind,
                 "icon": raw.get("icon") if raw.get("icon") in ICONS else "",
                 "color": str(raw.get("color")) if re.fullmatch(r"#[0-9a-fA-F]{6}", str(raw.get("color"))) else "",
                 "description": truncate(str(raw.get("description") or "").strip(), 1000),
                 "group": _s(raw.get("group"), 20),
                 "grows": bool(raw.get("grows"))}  # moves in play by its steps (app/levels.py)
    change = raw.get("change") if isinstance(raw.get("change"), dict) else {}
    out["change"] = {k: max(0, min(LIMIT, _int(change.get(k), d))) for k, d in SIZES.items()}
    if kind == "number":
        low = _int(raw.get("min"), 0)
        high = max(low, _int(raw.get("max"), max(low, 100)))
        out |= {"min": low, "max": high, "default": max(low, min(high, _int(raw.get("default"), low))),
                "unit": _s(raw.get("unit"), 10)}
    else:
        rungs = _list(raw.get("rungs"))
        start = _s(raw.get("default"))
        out |= {"rungs": rungs, "default": start if start in rungs else (rungs[0] if rungs else "")}
    levels = []
    for lv in (raw.get("levels") if isinstance(raw.get("levels"), list) else [])[:MAX_LEVELS]:
        if isinstance(lv, dict) and _s(lv.get("name")):
            levels.append({"name": _s(lv["name"]), "from": _s(lv.get("from"), 30), "to": _s(lv.get("to"), 30),
                           "prompt": truncate(str(lv.get("prompt") or "").strip(), 200),
                           "unlocks": truncate(str(lv.get("unlocks") or "").strip(), 300)})
    out |= {"levels": levels, "per_tier": _pairs(raw.get("per_tier")), "starts": _list(raw.get("starts"), 60, 12)}
    return out


def _combat(raw: dict, names: dict[str, str]) -> dict:
    """The Combat area made safe. `names`: the card's stats, lower case -> as written."""
    axes_in = raw.get("axes") if isinstance(raw.get("axes"), dict) else {}
    axes = {}
    for axis in AXES:
        sources = []
        for src in (axes_in.get(axis) if isinstance(axes_in.get(axis), list) else [])[:6]:
            if isinstance(src, dict) and (stat := names.get(_s(src.get("stat"), 30).lower())):
                sources.append({"stat": stat, "tier": names.get(_s(src.get("tier"), 30).lower(), ""),
                                "talent": names.get(_s(src.get("talent"), 30).lower(), ""),
                                "magic": bool(src.get("magic"))})
        axes[axis] = sources
    words = raw.get("words") if isinstance(raw.get("words"), dict) else {}
    said = raw.get("sentences") if isinstance(raw.get("sentences"), dict) else {}
    sentences = {}
    for axis in AXES:
        row = said.get(axis) if isinstance(said.get(axis), dict) else {}
        kept = {k: truncate(str(row[k]).strip(), 200) for k in COMBAT_LEVELS if str(row.get(k) or "").strip()}
        if kept:
            sentences[axis] = kept
    return {"style": raw.get("style") if raw.get("style") in STYLES else "free", "axes": axes,
            "words": {k: _list(words.get(k), 40, 30) for k in COMBAT_WORDS},
            "strain_name": _s(raw.get("strain_name"), 40), "sentences": sentences,
            "held_rules": _list(raw.get("held_rules"), 100, 8)}


def normalize(raw) -> dict:
    """Make a card's stats safe ({} when it has none)."""
    if not isinstance(raw, dict):
        return {}
    stats, seen = [], set()
    for s in raw.get("stats") if isinstance(raw.get("stats"), list) else []:
        if isinstance(s, dict) and _s(s.get("name"), 30) and _s(s["name"], 30).lower() not in seen and len(stats) < MAX_STATS:
            seen.add(_s(s["name"], 30).lower())
            stats.append(_stat(s))
    if not stats:
        return {}
    names = {s["name"].lower(): s["name"] for s in stats}
    rules = []
    for r in (raw.get("zero_rules") if isinstance(raw.get("zero_rules"), list) else [])[:MAX_RULES]:
        if not isinstance(r, dict):
            continue
        stat, other = names.get(_s(r.get("stat"), 30).lower()), names.get(_s(r.get("set"), 30).lower())
        if stat and other:
            rules.append({"stat": stat, "set": other, "value": _int(r.get("value"), 0),
                          "lock": [names[x.lower()] for x in _list(r.get("lock"), 30, 8) if x.lower() in names]})
    out = {"stats": stats, "zero_rules": rules}
    if isinstance(raw.get("combat"), dict):  # only when the card wrote one
        out["combat"] = _combat(raw["combat"], names)
    return out


# ------------------------------------------------------------------ a character's own values (npc["stats"])
def npc_values(raw) -> dict[str, str]:
    """{stat name: value} as written on the card's character; empty ones are dropped."""
    if not isinstance(raw, dict):
        return {}
    return {_s(k, 30): _s(v, 30) for k, v in list(raw.items())[:MAX_STATS] if _s(k, 30) and _s(v, 30)}


def fit(stat: dict, value) -> str:
    """The value as this stat takes it: a number inside its range or one of its rungs ('' when neither)."""
    text = _s(value, 30)
    if stat["kind"] == "number":
        m = re.search(r"-?\d+", text)
        return str(max(stat["min"], min(stat["max"], int(m.group(0))))) if m else ""
    return next((r for r in stat["rungs"] if r.lower() == text.lower()), "")


def fitted(stats: dict, raw) -> dict[str, str]:
    """A character's values that are stats of this card, made to fit them."""
    have = {k.lower(): v for k, v in npc_values(raw).items()}
    return {s["name"]: v for s in (stats or {}).get("stats", []) if (v := fit(s, have.get(s["name"].lower(), "")))}


# ------------------------------------------------------------------ reading the card's own patterns
_GRADE = r"(?:SSS|SS|S|[A-F])[+-]?"
_NUMBERS = re.compile(r"([A-Z][\w ]{1,24}?)\s*\[\s*(\d{1,4})\s*-\s*(\d{1,5})\s*\]")
_GRADED = re.compile(rf"\(\s*({_GRADE})\s+to\s+({_GRADE})(?![\w+-])[^)]*\)\s*:?\s*((?:\n\s*[-•*]\s*[^\n]+)+)")
_LABEL = r"(?P<label>[A-Z][\w' ]{1,24}?)\s*(?:\([^)\n]*\))?\s*:\s*"
_CHAIN = re.compile(_LABEL + r"(?P<chain>[A-Z][\w' -]*(?:\([^)\n]*\))?(?:\s*>\s*[A-Z][\w' -]*(?:\([^)\n]*\))?){2,})")
_RANGE = re.compile(_LABEL + r"(?P<low>\d{1,2})-\s*(?:to\s*)?(?P<high>\d{1,2})-(?P<word>[A-Z]\w+)")


def _rungs(chain: str) -> list[str]:
    """'Beginner > Expert (Low, Mid)' -> ['Beginner', 'Expert (Low)', 'Expert (Mid)']."""
    out = []
    for step in chain.split(">"):
        m = re.match(r"\s*([^(]+?)\s*(?:\(([^)]*)\))?\s*$", step)
        if not m:
            continue
        subs = [x.strip() for x in (m[2] or "").split(",") if x.strip()]
        out += [f"{m[1]} ({x})" for x in subs] or [m[1]]
    return out


def read(texts: list[str]) -> dict:
    """The stats a card spells out in clear patterns ({} when it has none). Nothing is guessed."""
    text = "\n".join(t for t in texts if t)
    found: list[dict] = []

    def add(stat: dict) -> None:
        names = {s["name"].lower() for s in found}
        if stat["name"].lower() in names:
            stat["name"] = f"{stat['name']} tier"
        if stat["name"].lower() not in names:
            found.append(stat)

    for m in _NUMBERS.finditer(text):  # "Magic [1-10]"
        name = m[1].strip()
        if int(m[2]) < int(m[3]) and name.lower() not in {s["name"].lower() for s in found}:
            add({"name": name, "kind": "number", "min": int(m[2]), "max": int(m[3]), "group": "attribute"})
    for m in _GRADED.finditer(text):  # "(D- to SSS+ | ...):" and the list under it
        if m[1] not in GRADES or m[2] not in GRADES:
            continue
        rungs = GRADES[GRADES.index(m[1]): GRADES.index(m[2]) + 1]
        for name in re.findall(r"\n\s*[-•*]\s*([A-Z][\w ]{1,24}?)\s*:\s*\[", m[3]):
            add({"name": name, "kind": "ladder", "rungs": rungs, "group": "status"})
    for m in _CHAIN.finditer(text):  # "Aura: Beginner > Expert (Low, Mid) > Master"
        add({"name": m["label"].strip(), "kind": "ladder", "rungs": _rungs(m["chain"]), "group": "tier"})
    for m in _RANGE.finditer(text):  # "Magic: 1- to 9-Circle"
        if int(m["low"]) < int(m["high"]):
            add({"name": m["label"].strip(), "kind": "ladder", "group": "tier",
                 "rungs": [f"{i}-{m['word']}" for i in range(int(m["low"]), int(m["high"]) + 1)]})
    return normalize({"stats": found})


def card_texts(card: dict) -> list[str]:
    """Where a card describes its system: its texts and its lorebook."""
    info = card.get("information") or {}
    texts = [str(info.get(k) or "") for k in ("description", "scenario", "system_prompt", "post_history")]
    texts += [str(card.get(k) or "") for k in ("system_rules", "world", "sheet_template")]
    return texts + [str(e.get("content") or "") for e in (card.get("lorebook") or {}).get("entries", [])]


def merge(have: dict, more: dict, add_new: bool = True) -> dict:
    """`more` fills the empty boxes of `have`; nothing written is ever changed."""
    stats = [dict(s) for s in (have or {}).get("stats", [])]
    by_name = {s["name"].lower(): s for s in stats}
    for new in (more or {}).get("stats", []):
        old = by_name.get(new["name"].lower())
        if old is None:
            if add_new:
                stats.append(new)
                by_name[new["name"].lower()] = new
            continue
        for key, value in new.items():
            if key != "name" and value not in (None, "", [], {}) and old.get(key) in (None, "", [], {}):
                old[key] = value
    return normalize({"stats": stats, "zero_rules": (have or {}).get("zero_rules") or (more or {}).get("zero_rules"),
                      "combat": (have or {}).get("combat") or (more or {}).get("combat")})


# ------------------------------------------------------------------ the sheet is filled from lists (M6 piece 2)
MAX_CHOICES = 201  # a wider number range stays typed


def _used(card_stats: dict, start_name: str) -> dict[str, dict]:
    """The stats of this start, by name in lower case."""
    return {s["name"].lower(): s for s in (card_stats or {}).get("stats", []) if not s["starts"] or start_name in s["starts"]}


def _sheet_fields(groups: list) -> dict[str, dict]:
    return {f["key"].lower(): f for g in groups for f in g["fields"]}


def _parts(stats: dict, fields: dict) -> dict[str, list[dict]]:
    """Ladders with no field of their own, kept in the field named like their group ('Tier' and group 'tier')."""
    out: dict[str, list[dict]] = {}
    for name, s in stats.items():
        group = s["group"].lower()
        if s["kind"] == "ladder" and s["rungs"] and name not in fields and group in fields and group not in stats:
            out.setdefault(group, []).append(s)
    return out


def _choices(stat: dict) -> list[str]:
    if stat["kind"] == "ladder":
        return list(stat["rungs"])
    if stat["max"] - stat["min"] >= MAX_CHOICES:
        return []
    return [str(i) for i in range(stat["min"], stat["max"] + 1)]


def form(groups: list, card_stats: dict, start_name: str = "") -> list:
    """A copy of the sheet's groups (statusbook.sheet_form) where a field that is a stat gets `options` and `default`,
    and a group field gets `parts` ({name, options}). The other fields stay typed."""
    out = [{**g, "fields": [dict(f) for f in g["fields"]]} for g in groups]
    stats, fields = _used(card_stats, start_name), _sheet_fields(out)
    triggers = {r["stat"].lower() for r in (card_stats or {}).get("zero_rules", [])}
    for key, field in fields.items():
        stat = stats.get(key)
        if stat and (options := _choices(stat)):
            if key in triggers and stat["kind"] == "number" and "0" not in options:
                options = ["0", *options]
            field.update(options=options, default=str(stat["default"]))
    for key, ladders in _parts(stats, fields).items():
        fields[key]["parts"] = [{"name": s["name"], "options": list(s["rungs"])} for s in ladders]
    return out


def _locked_value(stat: dict, field: dict) -> str:
    """Where a locked stat sits: no tier, the lowest step with no EXP, or the lowest number."""
    if stat["kind"] == "number":
        return str(stat["min"])
    if stat["group"].lower() == "tier" or not stat["rungs"]:
        return "None"
    return f"{stat['rungs'][0]} [0/{field.get('max', 100)}]" if field.get("progress") else stat["rungs"][0]


def zero_effects(card_stats: dict, groups: list, start_name: str = "") -> list[dict]:
    """What each zero rule does to this sheet: `when` that field is "0", the fields in `force` hold those values and
    the parts in `drop` ({field, stat}) are removed from their group field."""
    stats, fields = _used(card_stats, start_name), _sheet_fields(groups)
    inside = {s["name"].lower(): fields[key]["key"] for key, ladders in _parts(stats, fields).items() for s in ladders}
    out = []
    for rule in (card_stats or {}).get("zero_rules", []):
        zero, other = rule["stat"].lower(), rule["set"].lower()
        if zero not in stats or zero not in fields:
            continue
        force = {fields[zero]["key"]: "0"}
        if other in stats and other in fields and other != zero:
            force[fields[other]["key"]] = str(rule["value"])
        drop = []
        for name in (x.lower() for x in rule["lock"]):
            if name in (zero, other) or name not in stats:
                continue
            if name in fields:
                force[fields[name]["key"]] = _locked_value(stats[name], fields[name])
            elif name in inside:
                drop.append({"field": inside[name], "stat": stats[name]["name"]})
        out.append({"when": fields[zero]["key"], "force": force, "drop": drop})
    return out


NONE_OK = re.compile(r"(?<![\w-])none(?![\w-])", re.I)  # "[Title, or none]": the card allows having none


def fill_none(card_stats: dict, template: str, name: str, values: dict) -> dict:
    """What the start screen left blank and is really "none": every tier not picked, and fields whose hint says none.
    The Aedo then reads "none" instead of nothing. Text the app does not understand is left as it is."""
    out = dict(values or {})
    groups = statusbook.sheet_form(template)
    for field in (f for g in form(groups, card_stats, name) for f in g["fields"]):
        key = field["key"]
        value = str(out.get(key) or "").strip()
        if value.lower() == "none":
            value = ""
        if field.get("parts"):
            pieces = [p.strip() for p in value.split(";") if p.strip()]
            named = {p.partition(":")[0].strip().lower() for p in pieces if ":" in p}
            if all(":" in p for p in pieces):
                pieces += [f"{p['name']}: none" for p in field["parts"] if p["name"].lower() not in named]
                out[key] = "; ".join(pieces)
        elif not value and NONE_OK.search(field["hint"]):
            out[key] = "none"
    return out


def start_name(scenario: dict) -> str:
    """The name of this game's start, as the stats' `starts` list it."""
    return (scenario.get("route") or {}).get("name") or routes.starts_of(scenario)[0]["name"]


def enforce(scenario: dict, state: dict) -> None:
    """Apply the zero rules to a game's sheet: write the forced values, take out the removed tiers and remember both
    (`sheet_locks`, `sheet_drops`) so nothing writes them again. Worked out anew each time from the sheet itself."""
    floors(scenario, state)  # app/cardextras.py: what comes with a field that changed
    state.pop("sheet_locks", None)
    state.pop("sheet_drops", None)
    stats, tpl = normalize(scenario.get("card_stats")), statusbook.template_of(scenario)
    if not stats.get("zero_rules") or not tpl:
        return
    sheet = dict(state.get("card_status") or {})
    locks: dict[str, str] = {}
    drops: dict[str, dict] = {}
    by_name = {s["name"]: s for s in stats["stats"]}
    for effect in zero_effects(stats, statusbook.sheet_form(tpl), start_name(scenario)):
        if str(sheet.get(effect["when"], "")).strip() != "0":
            continue
        locks.update(effect["force"])
        for d in effect["drop"]:
            entry = drops.setdefault(d["field"], {"names": [], "rungs": []})
            entry["names"].append(d["stat"])
            entry["rungs"] += by_name[d["stat"]]["rungs"]
    if not locks:
        return
    sheet.update(locks)
    state["sheet_drops"] = drops
    for field in drops:
        if sheet.get(field):
            sheet[field] = statusbook.locked_value(state, field, str(sheet[field]))
    state["card_status"], state["sheet_locks"] = sheet, locks
    if not drops:
        state.pop("sheet_drops")


# ------------------------------------------------------------------ the AI fills the gaps
LIST_ASK = ('List the stats, attributes, ranks and level ladders this roleplay card defines for characters. Only what '
            'the card states; invent nothing. JSON: {"stats":[{"name":"","kind":"number or ladder","min":0,"max":100,'
            '"rungs":["lowest","highest"],"group":""}]}. No stats: {"stats":[]}.')
DETAIL_ASK = ('For each of these stats of the card, write what the card says: "description" (what makes it go up or '
              'down) and "levels" (name, from, to, prompt: one sentence on what that level means, unlocks: what it '
              'allows). Leave out what the card does not say. JSON: {"stats":[{"name":"","description":"","levels":[]}]}.')
PER_CALL = 5


async def _ask(llm, instructions: str, text: str, extra: str = "") -> dict:
    raw = await llm.chat([{"role": "system", "content": instructions},
                          {"role": "user", "content": f"CARD:\n{truncate(text, 7000)}\n{extra}\nOutput the JSON now."}],
                         temperature=0.2, max_tokens=900)
    data = extract_json(raw)
    return data if isinstance(data, dict) else {}


async def fill(llm, text: str, have: dict) -> dict:
    """The AI's draft of what is empty. A card with no stats read yet gets a list first."""
    have = normalize(have)
    if not have:
        have = normalize(await _ask(llm, LIST_ASK, text))
    empty = [s["name"] for s in have.get("stats", []) if not s["description"] or not s["levels"]]
    for i in range(0, len(empty), PER_CALL):
        names = empty[i:i + PER_CALL]
        got = normalize(await _ask(llm, DETAIL_ASK, text, "STATS: " + ", ".join(names)))
        for stat in got.get("stats", []):  # only the words: the model never changes numbers or rungs
            for key in set(stat) - {"name", "description", "levels"}:
                stat[key] = None
        have = merge(have, got, add_new=False)
    return have
