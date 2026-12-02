"""Places of a card: locations with a fixed picture chosen by the card's creator (from the PC or a link).

When the story arrives at a place the card knows, its picture is shown above the reply right away: nothing is
painted, nothing leaves the PC. Places without a picture can still be painted by the scene-picture service.
"""
from __future__ import annotations

import re
import unicodedata

from .portraits import _url
from .util import truncate

MAX_PLACES = 60


def _norm(text: str) -> str:
    t = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"\b(the|a|an|o|a|os|as|de|da|do|of)\b", " ", t)
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def normalize_places(raw) -> list[dict]:
    out, seen = [], set()
    for p in raw if isinstance(raw, list) else []:
        if not isinstance(p, dict) or not str(p.get("name", "")).strip():
            continue
        name = truncate(str(p["name"]).strip(), 80)
        if name.lower() in seen:
            continue
        seen.add(name.lower())
        aliases = [truncate(str(a).strip(), 60) for a in (p.get("aliases") or []) if str(a).strip()][:8] \
            if isinstance(p.get("aliases"), list) else []
        out.append({"name": name, "aliases": aliases, "picture": _url(p.get("picture")),
                    "description": truncate(str(p.get("description", "")), 600),
                    **({"hidden": True} if p.get("hidden") else {})})  # the player sees it once the story names it
        if len(out) == MAX_PLACES:
            break
    return out


def find_place(places: list[dict], location: str) -> dict | None:
    """The card's place for the story's current location ("Grand Hall of Vellmar" finds "Grand Hall")."""
    loc = _norm(location)
    if not loc:
        return None
    best, score = None, 0
    for p in places or []:
        for name in [p["name"], *p.get("aliases", [])]:
            n = _norm(name)
            if not n:
                continue
            s = 3 if n == loc else 2 if re.search(rf"\b{re.escape(n)}\b", loc) else 1 if re.search(rf"\b{re.escape(loc)}\b", n) else 0
            if s > score or (s == score and s and best and len(n) > len(_norm(best["name"]))):
                best, score = p, s
    return best if score else None


def known(places: list[dict], texts: list[str], location: str) -> list[dict]:
    """The places the player may see listed: a hidden one only after the story named it, or while they are in it."""
    story = _norm(" ".join(texts))
    here = find_place(places or [], location)
    return [p for p in places or [] if not p.get("hidden") or (here and here["name"] == p["name"])
            or any(_norm(n) and re.search(rf"\b{re.escape(_norm(n))}\b", story) for n in [p["name"], *p.get("aliases", [])])]


GOING = r"\b(?:go(?:es)?|walk\w*|head\w*|enter\w*|return\w*|run\w*|ride\w*|travel\w*|arriv\w*|step\w*|climb\w*|make my way|" \
        r"vou|vamos|caminh\w*|ando|entr[oa]\w*|volt\w*|corr\w*|sig[oa]|cheg\w*|sub[oi]\w*|desç\w*)\b"


# What a narrator says when the scene moves ("The guard led them to the edge of the cliff")
NARRATED = GOING.rsplit(")", 1)[0] + r"|led|lead\w*|follow\w*|reach\w*|approach\w*|bring\w*|brought|guid\w*|levou|levaram|chegou|chegaram)\b"


def destination(places: list[dict], text: str, going: str = GOING) -> str | None:
    """The card place the player says they go to ("I walk to the Library"). Speech and thoughts never count; the
    last place named after a movement word wins."""
    done = re.sub(r"\"[^\"]*\"|“[^”]*”|(?<!\w)'[^'\n]+'(?!\w)", " ", text or "")
    found = None
    for sentence in re.split(r"[.!?;\n]", done):
        if re.search(r"n't\b|\b(not|never|não|nunca)\b", sentence, re.I):
            continue
        move = re.search(going, sentence, re.I)
        if not move:
            continue
        rest = _norm(sentence[move.end():])
        hits = [(m.end(), p["name"]) for p in places or [] for name in [p["name"], *p.get("aliases", [])]
                if _norm(name) for m in re.finditer(rf"\b{re.escape(_norm(name))}\b", rest)]
        if hits:
            found = max(hits)[1]
    return found


def place_picture(place: dict) -> dict | None:
    if not place or not place.get("picture"):
        return None
    return {"prompt": place["name"], "seed": 0, "url": place["picture"], "place": place["name"]}


def places_section(places: list[dict], limit: int = 1500) -> str:
    """The card's known places for the Aedo (names and short descriptions), so the story uses their names."""
    rows = [f"- {p['name']}" + (f": {truncate(p['description'], 160)}" if p.get("description") else "") for p in places or []]
    if not rows:
        return ""
    return truncate("## Known places (use these names when the story goes there)\n" + "\n".join(rows), limit)
