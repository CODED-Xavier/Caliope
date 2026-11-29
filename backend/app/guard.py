"""Reply guard: what the story says that the app knows is wrong. Only a warning under the reply; nothing is cut.

Checked: the week day (cards with a calendar), amounts of money and pools the player is told they have, and a
character you hid from the scene who speaks. Family ties are checked in canon.py.
"""
from __future__ import annotations

import re

SPEAKS = r"(?:says|said|asks|asked|replies|shouts|whispers|diz|disse|pergunta|responde|grita|sussurra)"


def warnings(reply: str, *, today: str = "", weekdays: list[str] | None = None, amounts: dict | None = None,
             hidden: list[str] | None = None) -> list[str]:
    """`today`: the calendar's week day; `amounts`: {money or pool name: what the player has}."""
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
        first = re.escape(name.split()[0])
        if re.search(rf"\b(?:{re.escape(name)}|{first})\s+{SPEAKS}\b|\b{SPEAKS}\s+(?:{re.escape(name)}|{first})\b", text, re.I):
            out.append(f"Not here: {name} speaks, but you hid them from the scene")
    return list(dict.fromkeys(out))[:3]
