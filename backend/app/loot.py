"""Money and items the story gives or takes: the Aedo only writes a short tag, the app does the change.

    [[give: Rusty key]]   [[give: 2x Healing potion]]   [[take: Torch]]   [[gold: +15]]   [[gold: -3]]

The tags are taken out of the reply, and the change shows under it (undo takes it back). Buying and paying with the
buttons is already counted by the app, so tags on those turns are ignored.
"""
from __future__ import annotations

import re

from .util import truncate

TAG = re.compile(r"\[\[\s*(give|dar|take|tirar|gold|ouro)\s*:\s*([^\]\n]{1,60}?)\s*\]\]", re.I)
QTY = re.compile(r"^(?:(\d{1,3})\s*[x×]\s*(.+)|(.+?)\s*[x×]\s*(\d{1,3}))$", re.I)
MAX_ITEMS = 4

RULES = ("## Money and items (counted by the app)\nOnly when the player really receives or loses something in your reply, "
         "add a tag on its own line: [[give: Item]] or [[give: 2x Item]], [[take: Item]], [[gold: +15]] or [[gold: -3]]. "
         "Offers, prices and plans get no tag.")


def take_tags(reply: str) -> tuple[str, dict]:
    """(the reply without the tags, {gold_change, inventory_add, inventory_remove})."""
    out: dict = {"gold_change": 0, "inventory_add": [], "inventory_remove": []}

    def one(m):
        kind, text = m.group(1).lower(), m.group(2).strip()
        if kind in ("gold", "ouro"):
            n = re.match(r"^([+-])?\s*(\d{1,6})\b", text)
            if n:
                out["gold_change"] += -int(n[2]) if n[1] == "-" else int(n[2])
            return ""
        q = QTY.match(text)
        qty, name = (int(q[1] or q[4]), q[2] or q[3]) if q else (1, text)
        items = out["inventory_add" if kind in ("give", "dar") else "inventory_remove"]
        if len(items) < MAX_ITEMS and qty > 0 and name.strip():
            items.append({"name": truncate(name.strip(), 60), "qty": min(qty, 99)})
        return ""

    clean = TAG.sub(one, reply or "")
    if clean != reply:
        clean = re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+\n", "\n", clean)).strip()
    return clean, out
