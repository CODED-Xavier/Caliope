"""What the model used to be asked for, read by code. From the player's own message: what they did to someone
(attitude events of reputation.EVENTS) and what they promised; English and Portuguese, first person only; when in
doubt, nothing. And the story summary, made only of what was actually written (the model continued the story instead
of summarizing it, and what it invented came back as if it had happened)."""
from __future__ import annotations

import re

from . import canon
from .util import truncate
from .writing import is_gm_message, strip_thoughts

_NEGATED = re.compile(r"n't\b|\b(not|never|não|nunca|nem)\b", re.I)
# (event, what the player does or says, harmful: the person must be named, or "you" with only one there)
_DOES = [
    ("saved_life", r"\bi save (?:you|her|him|\w+'s life)\b|\bsalvo (?:você|a |o )", False),
    ("defended", r"\bi (?:defend|protect)\b|\b(?:defendo|protejo)\b", False),
    ("helped", r"\bi(?:'ll| will)? help\b|\blet me help\b|\bajudo\b|\bvou (?:te )?ajudar\b", False),
    ("gift", r"\bi (?:give|offer|hand)\b[^.!?]*\b(?:gift|present)\b|\bdou\b[^.!?]*\bpresente\b", False),
    ("shared_secret", r"\bi (?:tell|share)\b[^.!?]*\bsecret\b|\bconto\b[^.!?]*\bsegredo\b", False),
    ("kind_words", r"\bthank(?:s| you)\b|\bi (?:thank|compliment|praise)\b|\bobrigad[oa]\b|\b(?:agradeço|elogio)\b", False),
    ("respected", r"\bi(?:'m| am) sorry\b|\bi apologi[sz]e\b|\bme desculpe?\b|\bpeço desculpas?\b", False),
    ("attacked", r"\bi (?:attack|punch|strike|stab|slap|kick)\b|\b(?:ataco|soco|esfaqueio|chuto)\b|\bbato (?:n[ao]|em)\b", True),
    ("stole", r"\bi steal\b|\broubo\b", True),
    ("threatened", r"\bi threaten\b|\bameaço\b", True),
    ("mocked", r"\bi (?:mock|ridicule|laugh at)\b|\bzombo\b|\bdebocho\b", True),
    ("rude", r"\bi insult\b|\binsulto\b|\bshut up\b|\bcala a boca\b", True),
]
_PROMISE = re.compile(r"\bi (?:promise|swear)\b|\byou have my word\b|\bi owe you\b|\b(?:prometo|juro)\b|\bte devo\b|"
                      r"\bfico (?:te )?devendo\b", re.I)


def read(text: str, names: list[str], present: list[str], fighting: bool) -> tuple[list[dict], list[dict]]:
    """(relationship changes, character notes) from one message. `names`: who can be named; `present`: who is there."""
    if is_gm_message(text):
        return [], []
    text = strip_thoughts(text).replace("*", "").replace('"', " ").replace("“", " ").replace("”", " ")
    changes: dict[tuple[str, str], dict] = {}
    notes: list[dict] = []
    spoken_to = canon.people_in(text, names)
    for m in re.finditer(r"[^.!?\n]+[.!?]*", text):
        sentence = " ".join(m.group(0).split())
        if not sentence or _NEGATED.search(sentence):
            continue
        named = canon.people_in(sentence, names)
        # the person it is done to: named here; else the only one you name in the message; else the only one there
        one = named or (spoken_to if len(spoken_to) == 1 else present if len(present) == 1 else [])
        if _PROMISE.search(sentence) and len(one) == 1:
            notes.append({"npc": one[0], "note": truncate(f"The player said: {sentence}", 160)})
        for event, pattern, harmful in _DOES:
            if not re.search(pattern, sentence, re.I):
                continue
            who = one
            if harmful:
                if fighting:  # a spar or a battle: blows are the fight, not a grudge
                    break
                who = named or (present if len(present) == 1 and re.search(r"\b(you|você)\b", sentence, re.I) else [])
            if len(who) == 1:
                changes.setdefault((who[0], event), {"npc": who[0], "event": event, "delta": 0,
                                                     "reason": truncate(sentence.rstrip(".!?"), 60)})
            break  # one reading per sentence
    return list(changes.values()), notes


def _first_sentence(text: str) -> str:
    plain = re.sub(r"\[\[[^\]]*\]\]|!\[[^\]]*\]\([^)]*\)", " ", text or "").replace("*", "")
    plain = " ".join(plain.split())
    end = re.search(r"[.!?…][\"”]?(?=\s|$)", plain)
    return truncate(plain[:end.end()] if end else plain, 140)


def summary(rows: list[dict], names: list[str], max_chars: int) -> str:
    """One line per round: what you said or did, how the answer began and who was in it. The oldest go first."""
    lines, said = [], ""
    for row in rows:
        if row["role"] == "user":
            said = truncate(" ".join(strip_thoughts(row["content"]).split()), 90)
            continue
        if row.get("meta", {}).get("opening"):
            continue
        began = _first_sentence(row["content"])
        who = canon.people_in(row["content"], names)[:3]
        line = f"- You: {said} → {began}" if said else f"- {began}"
        lines.append(line + (f" (with {', '.join(who)})" if who else ""))
        said = ""
    while lines and len("\n".join(lines)) > max_chars:
        lines.pop(0)
    return "\n".join(lines)
