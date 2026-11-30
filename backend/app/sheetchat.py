"""Cards that create your character in the story (Lumencia asks for name, origin, department, attributes...):
when you answer with your sheet in the chat, the app reads it once and fills the Sheet tab.
"""
from __future__ import annotations

import re

from .util import as_int, extract_json, truncate

SCHEMA = {
    "type": "object",
    "properties": {
        "name": {"type": "string"},
        "race": {"type": "string"},
        "class": {"type": "string"},
        "background": {"type": "string"},
        "looks": {"type": "string"},
        "personality": {"type": "string"},
        "gold": {"type": "integer"},
        "attributes": {"type": "array", "items": {"type": "object", "properties": {"name": {"type": "string"}, "value": {"type": "integer"}}, "required": ["name", "value"]}},
        "other": {"type": "array", "items": {"type": "object", "properties": {"label": {"type": "string"}, "value": {"type": "string"}}, "required": ["label", "value"]}},
    },
    "required": ["name", "race", "class", "background", "looks", "personality", "gold", "attributes", "other"],
}

PROMPT = """The game asked the player to create their character, and the player answered. Read the player's answer
and copy their character sheet into JSON. Copy ONLY what the player wrote (use "" , 0 or [] for anything missing).
- name: the character's name. race: species or people. class: class, department, path or profession.
- background: origin and history, in a sentence or two. looks: appearance. personality: traits.
- gold: starting money if the player or the game's rules state it for their choice, else -1.
- attributes: every numbered attribute or stat (name and number), for example Magic 6, Martial 4.
- other: other sheet fields with a value, for example Tier: Beginner, Origin: Minor Noble, Body: C.

What the game asked:
{asked}

The player's answer:
{answer}"""

SHEET_HINT = re.compile(r"(name|nome|origin|department|class|classe|race|ra[cç]a|attribute|atributo|stat|tier|background)\s*[:\-]", re.I)


_LINE = re.compile(r"^\s*(?:[-*•]\s*)?\**([^:\n*]{2,30}?)\**\s*:\**\s*(\S.*?)\s*$")
_LABELS = {"name": ("name", "nome"), "race": ("race", "raça", "raca", "species", "espécie"),
           "class": ("class", "classe", "department", "departamento", "profession", "profissão"),
           "background": ("background", "history", "história", "antecedente"),
           "looks": ("looks", "appearance", "aparência", "aparencia"),
           "personality": ("personality", "personalidade", "traits"), "gold": ("gold", "ouro", "money", "dinheiro")}


def parse_sheet(text: str, status_fields: list[str] | None = None) -> dict | None:
    """A complete sheet written as "Field: value" lines, read by code. None, so the model reads it, when a line is
    prose, a label is unknown or a field of the card is missing (the model can work those out from the card)."""
    lines = [x for x in re.split(r"\n|;", text or "") if x.strip()]
    found = [_LINE.match(x) for x in lines]
    if len(found) < 3 or not all(found):
        return None
    fields = {f.lower(): f for f in status_fields or []}
    data: dict = {"gold": -1, "attributes": [], "other": [], "status": []}
    for m in found:
        label, value = m.group(1).strip(), m.group(2).strip()
        low = label.lower()
        key = next((k for k, names in _LABELS.items() if low in names), "")
        number = re.fullmatch(r"\d{1,3}", value)
        listed = re.findall(r"([^\W\d_][^,\d]{0,18}?)\s+(\d{1,3})(?=\s*(?:,|$))", value) if low in ("attributes", "atributos") else []
        if listed:
            data["attributes"] += [{"name": n.strip(), "value": int(v)} for n, v in listed]
            continue
        if not (key or number or low in fields):
            return None
        if low in fields:
            data["status"].append({"field": fields[low], "value": value})
        if key == "gold":
            data["gold"] = as_int(re.sub(r"\D", "", value) or -1, -1)
        elif key:
            data[key] = value
        elif number:
            data["attributes"].append({"name": label, "value": int(value)})
    if set(fields.values()) - {x["field"] for x in data["status"]}:
        return None
    return data


def looks_like_sheet(text: str) -> bool:
    """A message that is (probably) the player's character sheet: several "Field: value" lines, or a long answer
    naming sheet fields."""
    hits = len(SHEET_HINT.findall(text or ""))
    return hits >= 2 or (hits >= 1 and len(text) > 250)


def wanted(state: dict, user_count: int, text: str, status_fields: list[str] | None = None) -> bool:
    """Cards that create the character in the chat, or cards with their own status block (Tier, Attributes...):
    a sheet written in one of the first answers fills the Sheet tab and the status once."""
    return ((state.get("setup") == "card" or bool(status_fields)) and not state.get("sheet_from_chat")
            and user_count <= 4 and looks_like_sheet(text))


STATUS_PROMPT = """
The card keeps these status fields. In "status", give a value for every field the player's answer sets (copy the
player's words and numbers, in the field's format, for example Magic: 8, Body: D+ [0/100], Tier: 3-Circle).
Leave out fields the answer does not mention. Fields and current values: {fields}"""


async def read_sheet(llm, asked: str, answer: str, status_fields: list[str] | None = None,
                     current: dict | None = None) -> dict | None:
    schema = SCHEMA
    prompt = PROMPT.format(asked=truncate(asked, 3000), answer=truncate(answer, 3000))
    if status_fields:
        schema = {**SCHEMA, "properties": {**SCHEMA["properties"], "status": {"type": "array", "items": {
            "type": "object", "properties": {"field": {"type": "string", "enum": list(status_fields)}, "value": {"type": "string"}},
            "required": ["field", "value"]}}}, "required": [*SCHEMA["required"], "status"]}
        prompt += STATUS_PROMPT.format(fields="; ".join(f"{f} = {(current or {}).get(f, '-')}" for f in status_fields))
    raw = await llm.chat([{"role": "user", "content": prompt}], json_schema=schema, max_tokens=900, temperature=0.1)
    data = extract_json(raw or "")
    return data if isinstance(data, dict) else None


def apply_sheet(state: dict, data: dict, keep_existing: bool = False) -> list[str]:
    """Write the sheet into the game state. Returns what changed (for the 'changes' line).
    `keep_existing`: the player made the character on the start screen, so only empty boxes are filled."""
    p = state["player"]
    changes = []
    for key, field in (("name", "name"), ("race", "race"), ("class", "class"), ("background", "background"),
                       ("looks", "description"), ("personality", "traits")):
        val = truncate(str(data.get(key) or "").strip(), 900 if key == "background" else 300)
        if keep_existing and str(p.get(field) or "").strip() and p.get(field) != "Player":
            continue
        if val and val != p.get(field):
            p[field] = val
            changes.append(f"{field}: {truncate(val, 40)}")
    stats = {}
    for a in data.get("attributes") or []:
        if isinstance(a, dict) and str(a.get("name", "")).strip():
            stats[truncate(str(a["name"]).strip(), 20)] = max(0, min(999, as_int(a.get("value"), 0)))
    if len(stats) >= 2 and not keep_existing:
        p["stats"] = stats
        changes.append("attributes: " + ", ".join(f"{k} {v}" for k, v in stats.items()))
    gold = as_int(data.get("gold"), -1)
    if gold >= 0 and not state.get("gold"):
        state["gold"] = gold
        changes.append(f"money: {gold}")
    other = {truncate(str(o.get("label", "")).strip(), 30): truncate(str(o.get("value", "")).strip(), 80)
             for o in data.get("other") or [] if isinstance(o, dict) and str(o.get("label", "")).strip() and str(o.get("value", "")).strip()}
    if other:
        state.setdefault("card_status", {}).update(other)
        changes.append("sheet: " + ", ".join(f"{k} {v}" for k, v in list(other.items())[:4]))
    if changes:
        state["sheet_from_chat"] = True
    return changes
