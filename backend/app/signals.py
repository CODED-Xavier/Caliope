"""Cheap checks done by code that decide whether the tracker (a second, slower AI call) is needed this turn.

The tracker asks one question per kind of change (wounds, quests, travel, relationships, notes...). A question is
only asked when the exchange has words for it; with none, the app skips the call (the reply is ready seconds sooner)
and lets the tracker read those exchanges together a few turns later, so memories are still caught.
"""
from __future__ import annotations

import re

from .util import STOPWORDS

def _words(pattern: str) -> re.Pattern:
    return re.compile(rf"\b(?:{pattern})\b", re.I)


# one list per question the tracker can be asked; a question is only asked when its words show up
ASK = {
    "hp_change": _words(r"damage|wound\w*|hurt\w*|bleed\w*|injur\w*|heal\w*|poison\w*|stab\w*|slash\w*|bite|bites|bitten|"
                        r"burn(?:s|ed)?|dano|ferid\w*|machuc\w*|sangr\w*|cura\w*|veneno|envenen\w*"),
    "quests": _words(r"quests?|missions?|tasks?|jobs?|bounty|contract|miss[ãa]o|miss[õo]es|tarefa|contrato"),
    "location": _words(r"arriv\w*|enter\w*|leaves? (?:the|for)|left (?:the|for)|travel\w*|journey\w*|reach(?:es|ed)? the|"
                       r"head(?:s|ed)? (?:to|for|toward)|walk(?:s|ed)? (?:to|into)|go(?:es)? (?:to|into)|"
                       r"cheg\w*|entr[oa]\w*|sa[ií]\w* d\w+|viaj\w*|vou (?:para|até|ao|à)|"
                       r"walk(?:s|ed)? (?:away|off|out)|go(?:es)? (?:up|down|out|away|back|upstairs|downstairs)|i leave|"
                       r"vou embora|subo|desço"),
    "relationship_changes": _words(
        r"thank\w*|help\w*|sav(?:e|es|ed)|defend\w*|protect\w*|gift\w*|gives?|gave|promis\w*|swear\w*|secret\w*|kiss\w*|"
        r"flirt\w*|compliment\w*|prais\w*|apologi\w*|sorry|agree\w*|disagree\w*|refus\w*|insult\w*|mock\w*|lie|lies|lied|"
        r"threat\w*|attack\w*|strik\w*|hit|hits|steal\w*|stole|betray\w*|ignor\w*|laugh at|"
        r"obrigad\w*|agradec\w*|ajud\w*|salv\w*|defend\w*|proteg\w*|presente\w*|promet\w*|juro|segredo\w*|beij\w*|elogi\w*|"
        r"desculp\w*|concord\w*|discord\w*|recus\w*|insult\w*|zomb\w*|ment[ei]\w*|amea[çc]\w*|atac\w*|roub\w*|tra[ií]\w*|ignor\w*"),
    "character_notes": _words(r"promis\w*|swear\w*|vow\w*|owe[sd]?|debt|secret\w*|deal|grudge|never forgive|"
                              r"promet\w*|juro|jura\w*|devo|deve[ms]?|d[íi]vida|segredo\w*|acordo|rancor"),
    # "students" and "ready" are not study
    "exp_events": _words(r"study|studies|studied|studying|read|reads|reading|lesson\w*|lecture\w*|research\w*|train\w*|"
                         r"practi[cs]\w*|drill\w*|meditat\w*|breakthrough|estud(?:o|a|ei|ar|ando|ou)|li[çc][ãa]o|aula\w*|"
                         r"pesquis\w*|trein\w*|pratic\w*|medit\w*|avan[çc]o"),
    "status_changes": _words(r"rank\w*|tier|grade\w*|promot\w*|title|affiliation|join(?:s|ed)?|exp|points?|"
                             r"posto|n[íi]vel|grau|promov\w*|t[íi]tulo|filia[çc][ãa]o|pontos?"),
    "resource_changes": _words(r"cast\w*|spell\w*|power\w*|channel\w*|conjur\w*|feiti[çc]\w*|magia|poder\w*"),
    "system_changes": _words(r"buy|buys|bought|learn\w*|gain\w*|earn\w*|reward\w*|compr\w*|aprend\w*|ganh\w*|recompensa"),
    "time": _words(r"hours? later|next (?:morning|day)|sleeps?|slept|nightfall|dawn|sunrise|sunset|rain\w*|snow\w*|storm\w*|"
                   r"horas depois|dormi\w*|amanhecer|anoitecer|chov\w*|chuva|neve|tempestade"),
}
SAME = {"location": ("new_locations",), "time": ("weather",), "character_notes": ("memories",)}
CLOCK_WORDS = _words(r"hours? later|next (?:morning|day)|sleeps?|slept|nightfall|dawn|sunrise|sunset|"
                     r"horas depois|dormi\w*|amanhecer|anoitecer")
WEATHER_WORDS = _words(r"rain\w*|snow\w*|storm\w*|chov\w*|chuva|neve|tempestade")
CATCH_UP = 4  # replies the tracker may leave unread before it runs anyway
PERSON_VERB = (r"(?:says|said|asks|asked|smiles|nods|replies|grins|bows|laughs|speaks|waves|steps|looks|disse|diz|pergunta\w*|"
               r"sorri\w*|acena\w*|responde\w*|ri|olha)")
CAPITAL = re.compile(r"\b([A-Z\u00C0-\u00DD][a-z\u00E0-\u00FF]{2,})\b")
COMMON = STOPWORDS | {"not", "yes", "now", "then", "still", "just", "even", "only", "but", "well", "perhaps", "maybe", "why",
                      "how", "after", "before", "behind", "there", "here", "while", "suddenly", "finally", "instead",
                      "lord", "lady", "sir", "master", "mistress", "god", "gods", "não", "sim", "então",
                      "ainda", "depois", "antes", "aqui", "ali", "talvez", "senhor", "senhora", "deus"}


# these change the player's sheet: only what the player did, or what the story says about them
SHEET = {"hp_change", "exp_events", "status_changes", "system_changes", "resource_changes"}


def _about_you(exchanges: list[tuple[str, str]], player: str) -> str:
    names = [w for w in player.split() if len(w) > 2]
    who = re.compile(r"\b(?:you|your|yours|você|seu|sua" + "".join("|" + re.escape(n) for n in names) + r")\b", re.I)
    parts = []
    for user, reply in exchanges:
        parts.append(user)
        parts += [s for s in re.split(r"(?<=[.!?])\s+|\n+", reply) if who.search(s)]
    return "\n".join(parts)


def questions(exchanges: list[tuple[str, str]], known: list[str], resources: list[str] | None = None,
              fields: list[str] | None = None, player: str | None = None) -> set[str]:
    """The tracker questions these exchanges raise ({} = nothing to ask: skip the call).
    `known`: character names; `resources` and `fields`: pools and sheet fields whose mention matters.
    `player` (given: stricter): sheet questions only count what the player did or what is said about them."""
    text = "\n".join(f"{u}\n{r}" for u, r in exchanges)
    low = text.lower()
    out = {key for key, words in ASK.items() if words.search(text)}
    if resources and any(re.search(rf"\b{re.escape(r.lower())}\b", low) for r in resources):
        out.add("resource_changes")
    if fields and any(re.search(rf"\b{re.escape(f.lower())}\b", low) for f in fields):
        out |= {"status_changes", "system_changes"}
    if player is not None:
        mine = _about_you(exchanges, player)
        sure = {key for key in SHEET if key in ASK and ASK[key].search(mine)}
        if resources and any(re.search(rf"\b{re.escape(r.lower())}\b", mine.lower()) for r in resources):
            sure.add("resource_changes")
        if fields and any(re.search(rf"\b{re.escape(f.lower())}\b", mine.lower()) for f in fields):
            sure |= {"status_changes", "system_changes"}
        out = (out - SHEET) | sure
    here = any(re.search(rf"\b{re.escape(w)}\b", low) for n in known for w in n.lower().split() if len(w) > 2)
    if not here:  # nobody the player knows is in the scene: no one to change their mind
        out.discard("relationship_changes")
    for key, more in SAME.items():
        if key in out:
            out.update(more)
    return out


def offer_names(reply: str, known: list[str]) -> list[str]:
    """New people the reply brings in (at most 2), for an "Add Mira?" button: a name nobody knows that someone is
    "called", or that speaks or moves like a person."""
    out = []
    names = {w.lower() for k in known for w in re.findall(r"\w+", k)}
    for name in dict.fromkeys(CAPITAL.findall(reply or "")):
        if name.lower() in names or name.lower() in COMMON:
            continue
        n = re.escape(name)
        if re.search(rf"\b(?:named|called|chamad[oa])\s+{n}\b", reply) or re.search(rf"\b{n}\s+{PERSON_VERB}\b", reply) \
                or re.search(rf"\b{PERSON_VERB}\s+{n}\b", reply):
            out.append(name)
    return out[:2]


DOING = (  # what the player does (never what is only said) -> story minutes
    (45, re.compile(r"\b(eat|eats|dine|breakfast|lunch|dinner|meal|bathe|como|comemos|almoç\w*|jant\w*|refeição|banho)\b", re.I)),
    (30, re.compile(r"\b(walk|walks|travel\w*|ride|rides|march\w*|explore|search\w*|train|practi[cs]e|study|read|"
                    r"caminh\w*|viaj\w*|cavalg\w*|explor\w*|procur\w*|trein\w*|estud\w*|leio)\b", re.I)),
)


def exchange_minutes(player_text: str, reply: str) -> int:
    """How long this exchange takes in the story."""
    done = re.sub(r"\"[^\"]*\"|“[^”]*”|(?<!\w)'[^'\n]+'(?!\w)", " ", player_text or "")
    talk = quiet_minutes(player_text, reply)
    return max([talk] + [minutes for minutes, words in DOING if words.search(done)])


def quiet_minutes(player_text: str, reply: str) -> int:
    """How long a turn of talk takes in the story (about 40 spoken words a minute)."""
    words = len(re.findall(r"\w+", f"{player_text} {reply}"))
    return max(2, min(15, round(words / 40)))
