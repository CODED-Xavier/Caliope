"""The shape of a reply, kept by code instead of asked of the model.

- Sentences where the narrator decides or thinks for the player are cut.
- After a short message, writing stops once somebody asks the player something.
- Paragraphs copied from the last replies are cut, and a reply that is mostly a copy is asked for again.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher

from .canon import KEPT_AT_LEAST

# only what no one but the player can know; what "you see" or "you feel" on the skin is narration and stays
_THINKS = (r"(?:decide[sd]?|resolve[sd]?|vows?|vowed|wonder(?:s|ed)?|think(?:s)? to yourself|thought to yourself|"
           r"can(?:'|’)?t help but (?:think|wonder|feel)|couldn(?:'|’)t help but (?:think|wonder|feel)|"
           r"find(?:s)? yourself (?:thinking|wondering)|found yourself (?:thinking|wondering)|know(?:s)? deep down)")
_SENTENCE = re.compile(r"(?<=[.!?…])(\s+)")


def cut_player_thoughts(reply: str, player: str = "") -> str:
    """Drop the sentences, outside speech, where the narrator thinks or decides for the player."""
    names = {x for x in ((player or "").strip(), *(player or "").split()[:1]) if x}
    who = "|".join(["you"] + [re.escape(x) for x in sorted(names, key=len, reverse=True)])
    starts = re.compile(rf"^[\s*_]*(?:(?:{who})\s+(?:(?:quietly|silently|suddenly|then|also)\s+)?{_THINKS}\b|"
                        rf"(?:a )?part of you (?:wants|wonders|knows)\b)", re.I)
    out, cut = [], False
    for paragraph in re.split(r"(\n\s*\n)", reply or ""):
        if not paragraph.strip() or any(q in paragraph for q in "\"“”«»"):  # speech is the character's own
            out.append(paragraph)
            continue
        pieces = _SENTENCE.split(paragraph)
        kept = "".join(s + (pieces[i + 1] if i + 1 < len(pieces) else "")
                       for i, s in ((i, pieces[i]) for i in range(0, len(pieces), 2)) if not starts.match(s)).strip()
        cut = cut or kept != paragraph.strip()
        out.append(kept)
    if not cut:
        return reply
    text = re.sub(r"\n{3,}", "\n\n", "".join(out)).strip()
    return text if len(text) >= KEPT_AT_LEAST else reply


SHORT_MESSAGE = 160  # characters of the player's message
ENOUGH = 450         # characters written before a question may end the reply
_ASKS = re.compile(r"[\"“]([^\"“”]*\?)\s*[\"”]")


def asks_player(written: str, said: str, player: str = "") -> int:
    """Where a reply to a short message can end: after the first finished paragraph, past ENOUGH, in which somebody
    asks the player something. 0: keep writing."""
    if len((said or "").strip()) > SHORT_MESSAGE:
        return 0
    names = ["you", "your"] + (player or "").lower().split()[:1]
    to_player = re.compile(r"(?<!\w)(?:" + "|".join(re.escape(n) for n in names) + r")(?!\w)")
    end = 0
    for m in re.finditer(r"\n\s*\n", written):
        paragraph = written[end:m.start()]
        end = m.end()
        if m.start() >= ENOUGH and any(to_player.search(q.lower()) for q in _ASKS.findall(paragraph)):
            return m.start()
    return 0


COPY_OF = 0.85   # this alike, a paragraph is a copy
LONG = 80        # characters: shorter lines may well repeat
BACK = 8         # replies looked at
AGAIN = "[Write only what happens next. Do not retell or copy anything already written.]"
# after "/wait": a small model otherwise carries on with the conversation the clock has left behind
NEW_SCENE = ("[Time has passed and the last scene is finished. Begin somewhere else, at the new date and time, with what the "
             "hour and day would normally hold. Do not continue or repeat the earlier talk, and nobody is still there "
             "without a reason.]")
SCENE_BREAK = "\n\n* * *"
# a line that is only a sheet the model made up: "**Bond: 45**", "**『Spell name』**", a lone "**"
_SHEET_LINE = re.compile(r"\*\*\s*(?:[^*:]{1,40}:\s*[+-]?\d{1,4}%?\s*|『[^』]*』\s*)\*\*|\*\*")
_EDGE_BREAK = re.compile(r"\A(?:\s*\*(?: \*){1,2}[ \t]*(?:\n|\Z))+|(?:(?:\n|\A)[ \t]*\*(?: \*){1,2}\s*)+\Z")  # SCENE_BREAK, copied


def drop_sheet_lines(reply: str, fields: list[str]) -> str:
    """The reply without lines that are only an invented sheet (the app keeps the real one): a bold "Label: number",
    a bold 『title』, or a bold name of a sheet field with nothing after it."""
    empty = {f"**{f.strip().lower()}:**" for f in fields}
    kept = [line for line in str(reply or "").splitlines()
            if not (_SHEET_LINE.fullmatch(line.strip()) or line.strip().lower() in empty)]
    out = _EDGE_BREAK.sub("", re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip()).strip()
    return out or reply


_TAG = re.compile(r"\[\[[^\]\n]*\]\]")


def _long(paragraph: str) -> str:
    text = " ".join(_TAG.sub(" ", paragraph).split()).lower()
    return text if len(text) >= LONG else ""


def _copies(paragraph: str, old: list[str]) -> bool:
    for other in old:
        m = SequenceMatcher(None, paragraph, other, autojunk=False)
        if m.real_quick_ratio() > COPY_OF and m.quick_ratio() > COPY_OF and m.ratio() > COPY_OF:
            return True
    return False


def _old(earlier: list[str]) -> list[str]:
    return [t for r in earlier[-BACK:] for p in re.split(r"\n\s*\n", r or "") if (t := _long(p))]


def cut_copied(reply: str, earlier: list[str]) -> tuple[str, bool]:
    """The reply without the paragraphs the last replies already told, and whether too little is new (then the
    reply is returned as it was)."""
    old = _old(earlier)
    parts = re.split(r"\n\s*\n", (reply or "").strip())
    kept = [p for p in parts if not (_long(p) and _copies(_long(p), old))]
    if len(kept) == len(parts):
        return reply, False
    out = "\n\n".join(kept).strip()
    if len(_TAG.sub("", out).strip()) < KEPT_AT_LEAST:
        return reply, True
    return out, False


def copying(written: str, earlier: list[str]) -> bool:
    """While writing: the first two long paragraphs finished are both copies, so there is no point going on."""
    old = _old(earlier)
    done = [t for p in re.split(r"\n\s*\n", written)[:-1] if (t := _long(p))]
    return len(done) >= 2 and all(_copies(t, old) for t in done[:2])
