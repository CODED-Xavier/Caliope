"""Family ties and other bonds are card data, checked by code (the 8B model invents them when it has to guess).

The card's `relations` field has one tie per line: "Name + Other name: what they are to each other".
- Only the ties of people in the scene are sent to the Aedo, with the rule that anything not listed is false.
- After a reply, a family claim the table does not back is flagged under the message.
- Lines where the Aedo speaks for the player are cut.
"""
from __future__ import annotations

import re

from .util import estimate_tokens

SECTION_TOKENS = 150
RULE = "Any family tie not listed here is false: never invent one, and a shared surname alone means nothing."

_LINE = re.compile(r"^\s*[-*•]?\s*([^:+&\n]+?)\s*[+&]\s*([^:+&\n]+?)\s*:\s*(\S.*?)\s*$")
_TITLES = {"princess", "prince", "professor", "headmaster", "headmistress", "lady", "lord", "sir", "duke", "duchess", "emperor",
           "empress", "king", "queen", "archbishop", "saint", "sister", "brother", "captain", "commander", "the", "of",
           "princesa", "professora", "diretora", "diretor", "duque", "imperador", "imperatriz"}
_KIN = (r"(?:(?:twin|older|younger|little|big|elder|eldest|adopted|adoptive|real|long-lost|mais velh[ao]|mais nov[ao]) )?"
        r"(?:(?:half|step)-?)?"
        r"(?:sisters?|brothers?|siblings?|twins?|mother|father|mom|mum|dad|daughters?|son|sons|cousins?|aunt|uncle|niece|nephew|"
        r"wife|husband|irmãs?|irmãos?|mãe|pai|filhas?|filhos?|prim[ao]s?|tia|tio|sobrinh[ao]|esposa|marido|gêmeas?|gêmeos?)")
_KIN_WORD = re.compile(rf"\b{_KIN}\b", re.I)
_NO_TIE = re.compile(r"^(no\b|none|not |sem |nenhum|não )", re.I)
_NEGATED = re.compile(r"\b(not|never|no|isn't|aren't|não|nem|nunca)\b", re.I)


def ties(table: str) -> list[tuple[str, str, str]]:
    return [m.groups() for m in (_LINE.match(x) for x in str(table or "").splitlines()) if m]


def _short(name: str) -> str:
    """The word a story calls someone by: the first that is not a title."""
    words = name.split()
    return next((w for w in words if w.lower() not in _TITLES), words[-1] if words else "")


def people_in(text: str, names: list[str]) -> list[str]:
    """The characters a text really names: the full name, or a part of it that is neither a title nor shared."""
    return [name for name, forms in name_forms(names).items()
            if any(re.search(rf"(?<!\w){re.escape(f)}(?!\w)", text, re.I) for f in forms)]


def name_forms(names: list[str]) -> dict[str, list[str]]:
    """What counts as saying each name: the full name, or a part of it that is neither a title nor shared."""
    words = {name: [w for w in name.split() if w.lower() not in _TITLES] for name in names}
    shared = [w.lower() for ws in words.values() for w in ws]
    return {name: [name, *(w for w in words[name] if len(w) > 2 and shared.count(w.lower()) == 1)] for name in names}


def _surname(name: str) -> str:
    words = [w for w in name.split() if w.lower() not in _TITLES]
    return words[-1] if len(words) > 1 else ""


def _same(a: str, b: str) -> bool:
    """"Anna" and "Anna Vale" are the same person; "Odile Vale" and "Anna Vale" are not."""
    return a.lower() == b.lower() or _short(a).lower() == _short(b).lower()


def _in(name: str, text: str) -> bool:
    return bool(re.search(rf"\b({re.escape(name)}|{re.escape(_short(name))})\b", text, re.I))


def section(table: str, names: list[str], recent: list[str]) -> str:
    """The ties of whoever is in the scene (both people present first), within SECTION_TOKENS."""
    listed = ties(table)
    if not listed:
        return ""
    text = " \n ".join(recent)
    here = lambda a, b: _in(a, text) + _in(b, text)
    rows = [(here(a, b), f"{a} + {b}: {kind}") for a, b, kind in listed]
    for i, a in enumerate(names):  # same surname, no line: say so, or the model makes them sisters
        for b in names[i + 1:]:
            if _surname(a) and _surname(a).lower() == _surname(b).lower() and not _related(listed, a, b, any_line=True):
                rows.append((here(a, b), f"{a} + {b}: no family tie is stated; do not invent one"))
    out = "## Family and ties (canon)\n" + RULE
    for score, line in sorted(rows, key=lambda r: -r[0]):
        if score and estimate_tokens(out + "\n" + line) <= SECTION_TOKENS:
            out += "\n" + line
    return out


def _related(listed, a: str, b: str, any_line: bool = False) -> bool:
    for x, y, kind in listed:
        if (_same(a, x) and _same(b, y)) or (_same(a, y) and _same(b, x)):
            if any_line or (_KIN_WORD.search(kind) and not _NO_TIE.match(kind)):
                return True
    return False


def invented_ties(reply: str, table: str, names: list[str]) -> list[str]:
    """Family claims between two known people that the card's table does not back. Quiet for cards without a table."""
    listed = ties(table)
    if not listed:
        return []
    forms: dict[str, str] = {}
    for full in [*names, *(n for a, b, _ in listed for n in (a, b))]:
        forms.setdefault(full.lower(), full)
        forms.setdefault(_short(full).lower(), full)
    alt = "|".join(re.escape(f) for f in sorted(forms, key=len, reverse=True) if len(f) > 2)
    if not alt:
        return []
    title = r"(?:(?:" + "|".join(t for t in _TITLES if t not in ("sister", "brother", "the", "of")) + r") )?"
    who = lambda tag: rf"\b{title}(?P<{tag}>{alt})\b"
    a, b = who("a"), who("b")
    gap = r"[^.!?\n\"]{0,30}?"
    of = r"(?:of|de|da|do)"
    art = r"(?:(?:the|a|an|o|uma|um|sua|seu) )?"
    patterns = [
        rf"{a}\s+(?:and|e)\s+{b}{gap}\b(?:are|were|são|eram)\b{gap}\b{_KIN}\b",
        rf"{a}['’]s\s+{_KIN}\b\s*,?\s*{b}",
        rf"{a}\s*,\s*{b}['’]s\s+{_KIN}\b",
        rf"{a}\s*(?:,|\bis\b|\bwas\b|\bé\b|\bera\b)\s*{art}{_KIN}\s+{of}\s+{b}",
        rf"{a}\s+(?:is|was|é|era)\s+{b}['’]s\s+{_KIN}\b",
    ]
    found: list[str] = []
    for pattern in patterns:
        for m in re.finditer(pattern, reply or "", re.I):
            x, y = forms[m["a"].lower()], forms[m["b"].lower()]
            if _same(x, y) or _NEGATED.search(m[0]) or _related(listed, x, y):
                continue
            line = f"{x} + {y}: \"{m[0].strip()}\""
            if not any(f.startswith(f"{x} + {y}:") or f.startswith(f"{y} + {x}:") for f in found):
                found.append(line)
    return found


# the private notes of the prompt ("[GM notes - private, never quote them]") copied into a reply
_WHOLE_NOTES = re.compile(r"\[{1,2}GM notes\b.*?\[End of GM notes\]{1,2}", re.I | re.S)
_NOTES_ON = re.compile(r"(?:\[{1,2}|\*\*)\s*(?:End of )?GM notes\b.*", re.I | re.S)


# the same notes written as tags: the block goes, and an unclosed one takes the rest
_TAGGED_NOTES = re.compile(r"<\s*GM[ _-]?notes?\b[^>\n]*>(?:.*?<\s*/\s*GM[ _-]?notes?\s*>|.*)|<\s*/\s*GM[ _-]?notes?\s*>",
                           re.I | re.S)


def cut_notes(reply: str) -> str:
    """A reply without the app's notes: a copied block is taken out, and from an unclosed marker on, all is cut."""
    text = _NOTES_ON.sub("", _WHOLE_NOTES.sub("", _TAGGED_NOTES.sub("", reply or "")))
    text = re.sub(r"\n{3,}", "\n\n", text)
    return re.sub(r"\n[ \t]*\[{1,2}[ \t]*$", "", text.rstrip()).strip()


_QUOTE_SAID = re.compile(r"[\"”]\s*,?\s*(?:he|she|they|ele|ela)\s+(?:said|asked|replied|answered|continued|added|"
                         r"whispered|murmured|disse|perguntou|respondeu)\b", re.I)
KEPT_AT_LEAST = 150  # characters of the reply before a takeover: with less, it is left as it is


def cut_takeover(reply: str, player: str) -> str:
    """Cut from where the narrator starts playing the player: a paragraph that begins with their name and speaks, or
    that begins with their name and is answered by "…," he/she said. What follows depends on it, so it goes too."""
    player = (player or "").strip()
    if not player:
        return reply
    who = "|".join(re.escape(x) for x in sorted({player, player.split()[0]}, key=len, reverse=True))
    starts = re.compile(rf"^[\s*_]*(?:{who})\b(?!['’]s)", re.I)
    parts = re.split(r"(\n\s*\n)", reply)
    said = re.compile(rf"[\"”]\s*,?\s*(?:{who})\s+(?:said|asked|replied|answered|disse|perguntou)\b", re.I)
    for i in range(0, len(parts), 2):
        if not starts.match(parts[i]):
            continue
        following = parts[i + 2] if i + 2 < len(parts) else ""
        if _QUOTE_SAID.search(parts[i]) or said.search(parts[i]) or _QUOTE_SAID.search(following) or said.search(following):
            kept = "".join(parts[:i]).rstrip()
            return kept if len(kept) >= KEPT_AT_LEAST else reply
    return reply


_YOU_SAID = re.compile(r"[,.!?…—-][\"”]\s*,?\s*you\s+(?:say|said|ask|asked|reply|replied|answer|answered)\b", re.I)


def cut_you_said(reply: str) -> str:
    """Drop the paragraphs where a second-person narrator puts words in the player's mouth ("…," you said)."""
    parts = re.split(r"\n\s*\n", reply)
    kept = [p for p in parts if not _YOU_SAID.search(p)]
    if len(kept) == len(parts):
        return reply
    out = "\n\n".join(kept).strip()
    return out if len(out) >= KEPT_AT_LEAST else reply


def fix_doubled_initials(reply: str, names: list[str]) -> str:
    """"Nnadia" is "Nadia": a slip of the model with the names it knows."""
    for word in {w for n in names for w in (n or "").split() if len(w) > 3 and w[0].isupper()}:
        reply = re.sub(rf"\b{word[0]}{word[0].lower()}+(?={re.escape(word[1:])}\b)", word[0], reply)
    return reply


def cut_player_speech(reply: str, player: str) -> str:
    """Drop the lines where the narrator speaks as the player ("Ilse: …", "Ilse says, “…”")."""
    player = (player or "").strip()
    if not player:
        return reply
    who = "|".join(re.escape(x) for x in sorted({player, player.split()[0]}, key=len, reverse=True))
    speaks = re.compile(rf"^[\s*_>]*(?:{who})\b[*_]*\s*(?:\([^)\n]*\)\s*)?[*_]*(?::|"
                        rf"\s+(?:says|said|replies|replied|answers|answered|asks|asked|diz|disse|responde|respondeu|pergunta)\b"
                        rf"[^\n]*[\"“«])", re.I)
    reply = cut_takeover(cut_you_said(reply), player)
    kept = [line for line in reply.split("\n") if not speaks.match(line)]
    if len(kept) == len(reply.split("\n")):
        return reply
    out = re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip()
    return out or reply
