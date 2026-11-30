"""Reply guard: what the story says that the app knows is wrong. Only a warning under the reply; nothing is cut.

Checked: the week day (cards with a calendar), amounts of money and pools the player is told they have, a
character you hid or took out of the scene who speaks, and a power the player is told they cast without having it.
Family ties are checked in canon.py.
"""
from __future__ import annotations

import re

SPEAKS = r"(?:says|said|asks|asked|replies|shouts|whispers|diz|disse|pergunta|responde|grita|sussurra)"
# "You cast Frozen Nova": only verbs that mean a power, and a name written with capitals
_CASTS = re.compile(
    r"\b(?:[Yy]ou (?:cast|unleash|invoke|conjure|channel|activate)|[Vv]ocê (?:conjura|invoca|lança|ativa|canaliza|libera))"
    r"(?:\s+(?:the|your|a|an|o|um|uma|sua|seu))?\s+[『*_\"“]*"
    r"([A-ZÀ-Ý][\w'-]+(?:(?:\s+(?:of|de|da|do))?\s+[A-ZÀ-Ý][\w'-]+){0,3})")


_TITLES = ("the", "duke", "duchess", "lady", "lord", "sir", "dame", "professor", "instructor", "captain", "saint",
           "prince", "princess", "king", "queen", "mr", "mrs", "ms", "dr", "o", "a")


def _speaks(name: str, text: str) -> bool:
    words = name.split()
    while len(words) > 1 and words[0].lower().rstrip(".") in _TITLES:  # "The Dean" is called Dean, never "The"
        words = words[1:]
    who = rf"(?:{re.escape(name)}|{re.escape(words[0])})"
    return bool(re.search(rf"\b{who}\s+{SPEAKS}\b|\b{SPEAKS}\s+{who}\b", text, re.I)
                or re.search(rf"(?:^|\n|[.!?\"”]\s+)\**{who}\**[ \t]*:", text, re.I))


def _unknown_powers(text: str, owned: list[str]) -> list[str]:
    have = [p.lower() for p in owned if p]
    if not have:
        return []
    # long quotes are someone talking ("if you cast…"); a short one is a power's name
    plain = re.sub(r"\"[^\"\n]*\"|“[^”\n]*”", lambda m: m.group(0) if len(m.group(0).split()) <= 3 else " ", text)
    return [f"Not on your sheet: {name}" for name in _CASTS.findall(plain)
            if not any(name.lower() in p or p in name.lower() for p in have)]


def warnings(reply: str, *, today: str = "", weekdays: list[str] | None = None, amounts: dict | None = None,
             hidden: list[str] | None = None, taken_out: list[str] | None = None, powers: list[str] | None = None) -> list[str]:
    """`today`: the calendar's week day; `amounts`: {money or pool name: what the player has}; `taken_out`: removed
    on the "In the scene" line; `powers`: what is on the sheet (None or empty: no sheet to check against)."""
    text = reply or ""
    out: list[str] = []
    if today and weekdays:
        days = "|".join(re.escape(d) for d in weekdays)
        for said in re.findall(rf"\b(?:today is|today's|it is|it's|hoje é)\s+({days})\b", text, re.I):
            if said.lower() != today.lower():
                out.append(f"Wrong day: the story says {said}, today is {today}")
    for name, have in (amounts or {}).items():
        n = re.escape(name)
        found = re.findall(rf"\b(?:you (?:now |still |only )?(?:have|carry)|você (?:ainda |só )?tem)\s+(\d{{1,6}})\s+{n}\b", text, re.I)
        found += re.findall(rf"\b(\d{{1,6}})\s+{n}\s+(?:left|remaining|restantes?)\b", text, re.I)
        for said in found:
            if int(said) != have:
                out.append(f"Wrong amount: the story says {said} {name}, you have {have}")
    for name in hidden or []:
        if _speaks(name, text):
            out.append(f"Not here: {name} speaks, but you hid them from the scene")
    for name in taken_out or []:
        if name not in (hidden or []) and _speaks(name, text):
            out.append(f"Not here: {name} speaks, but you took them out of the scene")
    out += _unknown_powers(text, powers or [])
    return list(dict.fromkeys(out))[:3]
