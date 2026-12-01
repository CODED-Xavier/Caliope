"""Card compiler: split a card's long description into "always in the prompt" blocks and keyword lore blocks.

No model is involved: every block is a copy of the card's own lines, so nothing can be invented. The result is
kept next to the card (data["compiled"]) and the original description is never changed: applied() swaps the
short version in only while a game builds its prompt.

    {"source": hash of the description it came from, "override": the owner's own short description or "",
     "use": the owner's switch (on by default), "blocks": [{"name", "keys", "text", "keep"}]}
"""
from __future__ import annotations

import hashlib
import re

from .util import estimate_tokens

DESCRIPTION_LIMIT = 1200   # tokens of the compiled description
BLOCK_CHARS = 1800         # a bigger block would not fit the lore budget, so it is cut at sentence ends
BLOCK_TOKENS_MAX = 700     # a lore block edited past this may never fit
MAX_BLOCKS = 300
MAX_KEYS = 10

_HEADING = re.compile(r"^\s*(#{1,6}\s+\S.*|\*\*[^*\n]+\*\*:?)\s*$")
_NAMED_BULLET = re.compile(r"^[-*•]\s*\**([^\W\d_a-z][^:\n]{0,40}?)\**\s*:\**\s")
_SENTENCE_END = re.compile(r"(?<=[.!?;])\s+")
_LABEL = re.compile(r"^[\[\s#*•\-]*([^:\[\]()\n*]{2,60}?)\**\s*(?:[:(\]]|\*\*|$)")
_WORD = r"[A-ZÀ-Þ][a-zß-ÿ]+(?:['’\-][A-Za-zÀ-ÿ]+)*"
_NAME_RUN = re.compile(rf"\b{_WORD}(?:[ \-](?:of |the |de |da |do )?{_WORD}){{0,3}}")
_RULE_LABEL = re.compile(r"\b(rules?|role|setting|premise|tone|world|canon|authority|regras?|premissa|tom|cen[aá]rio|mundo)\b", re.I)
_STOP = set("""a an the and or but nor if so as at by for from in into of off on onto to up with without within
he she it they we you i his her its their our your my this that these those there here then than when where while
who whom whose what which why how all any each every no not none only never always also both either neither some
such one two three four five six seven eight nine ten first second third last next new old other another same
is are was were be been being has have had do does did can could may might must shall should will would
write keep use see ask get give make take let may after before during until unless because since though although
however instead otherwise once per via vs etc low mid high main holy body cold house cast sheet list note rules rule role setting premise tone world
canon app player user character characters name names info status level levels year years day days
o os um uma e ou mas se de do da dos das em no na nos nas por para com sem que quem como quando onde ele ela
eles elas seu sua nunca sempre todo toda cada não sim também""".split())


def source_hash(description: str) -> str:
    return hashlib.sha1(" ".join((description or "").split()).encode("utf-8")).hexdigest()[:16]


def _sections(text: str) -> list[str]:
    """The card's own parts: heading sections, else paragraphs and flush-left lines."""
    lines = (text or "").replace("\r\n", "\n").split("\n")
    bullets = sum(1 for line in lines if _NAMED_BULLET.match(line)) >= 2
    blocks: list[list[str]] = []
    current: list[str] = []
    under_heading = blank = False

    def close():
        nonlocal current
        if any(line.strip() for line in current):
            blocks.append(current)
        current = []

    for line in lines:
        if not line.strip():
            blank = True
            if under_heading:
                current.append(line)
            else:
                close()
            continue
        heading = bool(_HEADING.match(line))
        named = bullets and bool(_NAMED_BULLET.match(line))
        flush = not re.match(r"^(\s|[-*•]\s|\d+[.)]\s)", line)
        introduces = bool(current) and not blank and current[-1].rstrip().endswith(":")
        if heading or named or (not under_heading and flush and not introduces):
            only_heading = [x for x in current if x.strip()]
            if not (named and len(only_heading) == 1 and _HEADING.match(only_heading[0])):
                close()  # a bare heading stays with the first bullet under it
        if heading:
            under_heading = True
        current.append(line)
        blank = False
    close()
    return ["\n".join(b).strip("\n").rstrip() for b in blocks]


def _fit(block: str) -> list[str]:
    """Cut an oversized block at line or sentence ends (never inside a word)."""
    if len(block) <= BLOCK_CHARS:
        return [block]
    units: list[tuple[str, str]] = []  # (separator before, text)
    for line in block.split("\n"):
        sep = "\n"
        for sentence in _SENTENCE_END.split(line):
            while len(sentence) > BLOCK_CHARS:
                cut = sentence.rfind(" ", 0, BLOCK_CHARS)
                cut = cut if cut > 0 else BLOCK_CHARS
                units.append((sep, sentence[:cut]))
                sentence, sep = sentence[cut:].lstrip(), " "
            units.append((sep, sentence))
            sep = " "
    out, current = [], ""
    for sep, unit in units:
        if current and len(current) + len(sep) + len(unit) > BLOCK_CHARS:
            out.append(current.strip())
            current = unit
        else:
            current = f"{current}{sep}{unit}" if current else unit
    if current.strip():
        out.append(current.strip())
    return out


def split_blocks(description: str) -> list[str]:
    return [part for block in _sections(description) for part in _fit(block)][:MAX_BLOCKS]


def _label(block: str) -> str:
    first = block.strip().split("\n")[0]
    m = _LABEL.match(first)
    label = (m.group(1) if m else "").strip(" .,-")
    if not label or len(label.split()) > 6:
        label = " ".join(first.lstrip("[#*•- ").split()[:5])
    return label.replace("{{", "").replace("}}", "").strip(" .,:;-]*")[:80]


def _key(word: str) -> str:
    """Short single words only match whole words, so "Dara" is not found inside "arena"."""
    return rf"/\b{re.escape(word)}\b/" if len(word) <= 5 and " " not in word else word


def _names(block: str) -> list[str]:
    """Capitalized names in a block, skipping the words that are only capitalized because a sentence starts."""
    found: list[str] = []
    starts = []
    for m in _NAME_RUN.finditer(block):
        words = [re.sub(r"['’]s$", "", w) for w in m.group(0).split(" ")]
        while words and words[0].lower() in _STOP:
            words = words[1:]
        while words and words[-1].lower() in _STOP:
            words = words[:-1]
        name = " ".join(words)
        if len(name) < 3:
            continue
        before = block[:m.start()].rstrip(" \t\"'“”*_")
        if len(words) == 1 and (not before or before[-1] in ".!?:\n[]#-•"):
            starts.append(name)
        else:
            found.append(name)
    # a word that starts a sentence counts when it also shows up mid-sentence
    found += [n for n in starts if n in found]
    return list(dict.fromkeys(found))


def _keys_for(blocks: list[str]) -> list[list[str]]:
    names = [_names(b) for b in blocks]
    spread: dict[str, int] = {}
    for found in names:
        for name in found:
            spread[name.lower()] = spread.get(name.lower(), 0) + 1
    out = []
    for block, found in zip(blocks, names):
        label = _label(block)
        words = label.split()
        keys = []
        # the block's own title: "Bastien Vane" also answers to "Bastien" and "Vane"
        if words and len(words) <= 4 and all(w[:1].isupper() for w in words if w.lower() not in _STOP):
            if any(w.lower() not in _STOP for w in words):
                keys.append(label)
                if 1 < len(words) <= 3 and _HEADING.match(block.split("\n")[0]) or _NAMED_BULLET.match(block):
                    keys += [w for w in words if len(w) >= 3 and w.lower() not in _STOP]
        rare = [n for n in found if spread[n.lower()] <= 2]  # names used all over the card would wake everything
        keys += sorted(rare, key=lambda n: (spread[n.lower()], -block.count(n)))
        unique = list({k.lower(): k for k in keys if len(k) >= 3}.values())[:MAX_KEYS]
        out.append([_key(k) for k in unique])
    return out


def draft(description: str) -> dict:
    texts = split_blocks(description)
    blocks = [{"name": _label(t), "keys": k, "text": t, "keep": False} for t, k in zip(texts, _keys_for(texts))]
    # Premise, tone and rules first, then blocks no keyword could ever wake, then the rest in card order.
    order = sorted(range(len(blocks)), key=lambda i: (
        0 if i == 0 or _RULE_LABEL.search(blocks[i]["name"]) else 1 if not blocks[i]["keys"] else 2, i))
    used = 0
    for i in order:
        cost = estimate_tokens(blocks[i]["text"])
        if used + cost <= DESCRIPTION_LIMIT:
            blocks[i]["keep"] = True
            used += cost
    return {"source": source_hash(description), "override": "", "use": True, "blocks": blocks}


def normalize_compiled(raw) -> dict | None:
    if not isinstance(raw, dict):
        return None
    blocks = []
    for b in raw.get("blocks", [])[:MAX_BLOCKS] if isinstance(raw.get("blocks"), list) else []:
        if not isinstance(b, dict) or not str(b.get("text", "")).strip():
            continue
        keys = b.get("keys") if isinstance(b.get("keys"), list) else []
        blocks.append({
            "name": str(b.get("name") or "")[:80],
            "keys": [str(k).strip()[:60] for k in keys[:30] if str(k).strip()],
            "text": str(b["text"])[:6000],
            "keep": bool(b.get("keep")),
        })
    override = str(raw.get("override") or "")[:20000]
    if not blocks and not override.strip():
        return None
    return {"source": str(raw.get("source") or "")[:40], "override": override, "use": raw.get("use") is not False,
            "blocks": blocks}


def description_of(compiled: dict) -> str:
    """What always goes into the prompt: the owner's own text, or the ticked blocks."""
    own = (compiled.get("override") or "").strip()
    return own or "\n".join(b["text"] for b in compiled.get("blocks", []) if b.get("keep"))


def entries_of(compiled: dict) -> list[dict]:
    """The other blocks as lorebook entries (only those a keyword can wake)."""
    return [{"id": 100000 + i, "name": b["name"] or f"Block {i + 1}", "keys": b["keys"], "secondary_keys": [],
             "content": b["text"], "enabled": True, "constant": False, "selective": False, "case_sensitive": False,
             "priority": 0, "insertion_order": i}
            for i, b in enumerate(compiled.get("blocks", [])) if not b.get("keep") and b.get("keys")]


def applied(scenario: dict) -> dict:
    """The scenario as the prompt sees it: the short description, and the other blocks as lore behind the card's own.

    The scenario itself comes back when the switch is off, the description changed after compiling, or the short
    version is empty. Nothing is saved: this is a copy."""
    compiled = scenario.get("compiled") or {}
    info = scenario.get("information") or {}
    if not compiled or compiled.get("use") is False or compiled.get("source") != source_hash(info.get("description", "")):
        return scenario
    short = description_of(compiled).strip()
    if not short:
        return scenario
    book = scenario.get("lorebook") or {}
    own = book.get("entries") or []
    # lore is picked by priority, then insertion order: the card's own entries must win the budget
    last = max((int(e.get("insertion_order", 0)) for e in own), default=0) + 1
    extra = [{**e, "insertion_order": last + e["insertion_order"]} for e in entries_of(compiled)]
    return {**scenario, "information": {**info, "description": short},
            "lorebook": {**book, "entries": own + extra}}


def _flat(text: str) -> str:
    return " ".join((text or "").split())


def report(description: str, compiled: dict) -> dict:
    """The safety check: what is in the prompt, what waits for a keyword, and what would be lost."""
    always = description_of(compiled)
    entries = entries_of(compiled)
    reachable = _flat(" ".join([always] + [e["content"] for e in entries]))
    missing = []
    for line in (description or "").replace("\r\n", "\n").split("\n"):
        for sentence in _SENTENCE_END.split(line):
            if _flat(sentence) and _flat(sentence) not in reachable:
                missing.append(_flat(sentence)[:160])
    loose = [b for b in compiled.get("blocks", []) if not b.get("keep")]
    return {
        "original_tokens": estimate_tokens(description),
        "description_tokens": estimate_tokens(always),
        "limit": DESCRIPTION_LIMIT,
        "entries": len(entries),
        "missing": missing,
        "no_keys": [b["name"] for b in loose if not b.get("keys")],
        "too_big": [b["name"] for b in loose if estimate_tokens(b["text"]) > BLOCK_TOKENS_MAX],
        "stale": compiled.get("source") != source_hash(description),
    }
