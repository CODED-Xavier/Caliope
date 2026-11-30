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


# a plan, a doubt or a "no": not something that happened
_UNSURE = re.compile(r"n't\b|\b(not|never|if|would|could|might|will|may|should|want\w*|going to|tomorrow|"
                     r"não|nunca|nem|se (?=eu\b|você\b|ele\b|ela\b)|pode\w*|poderia\w*|vai|vou|irá|quero|queria|amanhã)\b", re.I)
_SPOKEN = re.compile(r"\"[^\"\n]*\"|“[^”\n]*”|«[^»\n]*»")


def _happened(text: str):
    """Sentences that tell what happened: nothing said aloud, asked, planned or denied."""
    for m in re.finditer(r"[^.!?\n]+[.!?]*", _SPOKEN.sub(" ", (text or "").replace("*", ""))):
        sentence = " ".join(m.group(0).split())
        if sentence and not sentence.endswith("?") and not _UNSURE.search(sentence):
            yield sentence


# EXP outside fights (fights.EVENTS), from the player's own words
_STUDIES = [
    ("breakthrough", r"\bi (?:break through|have a breakthrough|reach a breakthrough)\b|\b(?:rompo (?:o|meu) limite|tenho um avanço)\b"),
    ("training", r"\bi(?:'m| am)? (?:train|practi[cs]e|drill|training|practi[cs]ing|drilling)\b|\b(?:treino|pratico)\b"),
    ("study", r"\bi(?:'m| am)? (?:study|research|studying|researching)\b|\b(?:estudo|pesquiso)\b"),
]


def study_events(user_text: str, stats: list[str]) -> list[dict]:
    """[{event, stat}] when you say you trained or studied and name the stat ("I train my Body"). Without a stat
    named, nothing: the second call still picks one."""
    if is_gm_message(user_text):
        return []
    out = []
    for sentence in _happened(strip_thoughts(user_text)):
        event = next((e for e, pattern in _STUDIES if re.search(pattern, sentence, re.I)), "")
        if event:
            out += [{"event": event, "stat": s} for s in stats if re.search(rf"(?<!\w){re.escape(s)}(?!\w)", sentence, re.I)][:1]
    return out[:2]


# wounds and pools, only when the story states the number
_N = r"(\d{1,3})"
_PTS = r"(?:\s+points?(?:\s+of)?|\s+pontos?(?:\s+de)?)?"
_HP = r"(?:HP|PV|hit points|health|vida)"
_HURT = [rf"\byou (?:take|suffer|receive) {_N}{_PTS}(?:\s+\w+)?\s+damage\b", rf"\byou lose {_N}{_PTS}\s+{_HP}(?!\w)",
         rf"\bvocê (?:sofre|recebe|leva) {_N}{_PTS}(?:\s+de)?\s+dano\b", rf"\bvocê perde {_N}{_PTS}(?:\s+de)?\s+{_HP}(?!\w)"]
_HEAL = [rf"\byou (?:recover|regain|heal|restore) {_N}{_PTS}\s+{_HP}(?!\w)",
         rf"\bvocê (?:recupera|cura|restaura) {_N}{_PTS}(?:\s+de)?\s+{_HP}(?!\w)"]
_SPENT = (r"you (?:spend|lose|use|burn)", r"você (?:gasta|perde|usa|consome)")
_BACK = (r"you (?:recover|regain|restore|gain)", r"você (?:recupera|restaura|ganha)")


def counted(reply: str, pools: list[str]) -> tuple[int, list[dict]]:
    """(HP change, pool changes) the story states in numbers: "you take 5 damage", "você gasta 3 de Mana"."""
    hp, changes = 0, []
    for sentence in _happened(reply):
        for sign, patterns in ((-1, _HURT), (1, _HEAL)):
            for pattern in patterns:
                hp += sum(sign * int(m) for m in re.findall(pattern, sentence, re.I))
        for pool in pools:
            if re.fullmatch(_HP, pool, re.I):
                continue
            name = re.escape(pool)
            for sign, (en, pt) in ((-1, _SPENT), (1, _BACK)):
                found = re.findall(rf"\b{en} {_N}{_PTS}\s+{name}(?!\w)", sentence, re.I)
                found += re.findall(rf"\b{pt} {_N}{_PTS}(?:\s+de)?\s+{name}(?!\w)", sentence, re.I)
                changes += [{"resource": pool, "delta": sign * int(n), "reason": ""} for n in found]
    return hp, changes


# time of day and weather on cards without a calendar: (English, Português, what the story says)
_TIMES = [
    ("morning", "manhã", r"the next (?:morning|day)\b|morning (?:comes|arrives|breaks)|na manhã seguinte|no dia seguinte|\bamanhece\b"),
    ("dawn", "amanhecer", r"dawn breaks|\bat sunrise\b|the sun rises|o sol nasce"),
    ("evening", "fim de tarde", r"the sun (?:sets|begins to set)|\bat sunset\b|dusk falls|o sol se põe|\bentardece\b"),
    ("night", "noite", r"night falls|\bnightfall\b|later that night|a noite cai|\banoitece\b"),
]
_SKIES = [
    ("rain", "chuva", r"(?:starts|begins) (?:to rain|raining)|rain (?:starts|begins) (?:to fall|falling)|começa a chover"),
    ("storm", "tempestade", r"a storm (?:breaks|rolls in|hits)|uma tempestade (?:cai|começa|chega|desaba)"),
    ("snow", "neve", r"(?:starts|begins) (?:to snow|snowing)|snow (?:starts|begins) (?:to fall|falling)|começa a nevar"),
    ("clear", "céu limpo", r"the rain (?:stops|ends)|the storm (?:passes|ends|clears)|the sky clears|a chuva para|a tempestade passa|"
                          r"o céu (?:se abre|limpa)"),
]


def sky(reply: str, language: str) -> tuple[str, str]:
    """(time of day, weather) the story says changed; "" for what it does not say. The last mention wins."""
    out = ["", ""]
    for sentence in _happened(reply):
        for i, table in enumerate((_TIMES, _SKIES)):
            for english, portuguese, pattern in table:
                if re.search(pattern, sentence, re.I):
                    out[i] = portuguese if language == "pt-BR" else english
    return out[0], out[1]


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
