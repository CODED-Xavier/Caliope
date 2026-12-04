"""The scene director (M7, docs/M7-DESIGN.md): who is here is kept by code, from the story and the player's
corrections, never decided by the model. English and Portuguese. When in doubt, nothing changes. The card's
schedules (npcs[].schedule: "days + parts of the day -> place") bring in who should be there, only when you arrive,
time skips or the part of the day changes; one new person a turn.

The list lives in the game state (state["present"]), so undo, rewind and re-send restore it:
  here   who is in the scene, most recently active first
  out    people the player removed: they stay out until the place changes or time skips
  called who the player spoke to this turn
  spoke  who spoke last in the last reply
  fixed  the player's corrections since that reply ({name: in or out}), kept when it is written again
  agenda who is here only because of the schedule (you have not spoken to them yet)
  at     [place, day, part of day] the schedule was last looked at
"""
from __future__ import annotations

import re

from .appearance import appearance_line
from . import canon, reputation, worldtime
from .places import GOING, destination, find_place
from .util import as_int, estimate_tokens, truncate
from .writing import is_gm_message, strip_thoughts

BLOCK_TOKENS = 300   # ceiling of the prompt block (estimate)
DETAILED = 3         # how many get attitude and profile; the others only their name
PROFILE_CHARS = 220
DAY_PARTS = ("dawn", "morning", "midday", "afternoon", "evening", "night")  # worldtime.part_of_day
SCHEDULE_ROWS = 12
GOAL_CHARS = 160

_NEGATED = re.compile(r"n't\b|\b(not|never|nobody|não|nunca|nem|ninguém)\b", re.I)
# before the name or the verb: it is remembered, imagined, asked about or only planned
_ONLY_TALK = re.compile(
    r"\b(remember\w*|think\w*|thought|dream\w*|imagin\w*|wonder\w*|if|where|whether|maybe|perhaps|when|once|yesterday|"
    r"told|about|that|how|like|lembr\w*|pens\w*|sonh\w*|onde|talvez|quando|ontem|sobre|que|como|se(?= ))\b", re.I)
_PLANNED = re.compile(r"\b(want\w*|wish\w*|plan\w*|going to|will|should|could|might|if|later|tomorrow|quero|queria|vou|"
                      r"preciso|pretendo|talvez|depois|amanhã|se)\b", re.I)
_QUOTED = re.compile(r"\"[^\"\n]*\"|“[^”\n]*”|«[^»\n]*»")
_SENTENCE = re.compile(r"[^.!?…\n]+[.!?…]*")
_ADVERBS = (r"(?:\s+(?:just|only|then|also|simply|softly|quietly|slowly|finally|suddenly|merely|now|still|\w+ly|\w+mente|"
            r"então|logo|apenas|só|também|se|lhe|me|te|nos))*")
_ACTS = (r"(?:says|said|asks|asked|replies|replied|answers|answered|smiles|smiled|grins|laughs|laughed|nods|nodded|shrugs|"
         r"sighs|frowns|looks|looked|glances|turns|turned|stands|sits|sat|walks|walked|steps|enters|entered|arrives|arrived|"
         r"approaches|leans|waves|waved|raises|crosses|takes|puts|holds|watches|speaks|whispers|murmurs|shouts|calls|blushes|"
         r"tilts|blinks|pauses|hesitates|gestures|reaches|moves|comes|came|joins|adds|continues|points|shakes|studies|stares|"
         r"snorts|chuckles|giggles|folds|offers|hands|gives|sets|picks|pulls|pushes|waits|stops|starts|begins|bows|rises|"
         r"appears|follows|opens|closes|slides|places|lifts|drops|scoffs|mutters|exclaims|interrupts|greets|beams|winces|"
         r"rolls|narrows|furrows|clears|is \w+ing|"
         r"diz|disse|pergunta|perguntou|responde|respondeu|sorri|sorriu|ri|riu|acena|assente|suspira|franze|olha|vira|"
         r"levanta|senta|caminha|anda|entra|entrou|chega|chegou|aproxima|inclina|cruza|pega|coloca|segura|observa|fala|"
         r"falou|sussurra|murmura|grita|chama|cora|pisca|hesita|gesticula|estende|move|vem|junta|acrescenta|continua|"
         r"aponta|balança|encara|dá|oferece|espera|começa|aparece|segue|abre|fecha|ergue|resmunga|exclama|interrompe|"
         r"cumprimenta|está \w+ndo)")
_SPEAKS = (r"(?:says|said|asks|asked|replies|answers|whispers|murmurs|shouts|mutters|adds|diz|disse|pergunta|responde|"
           r"sussurra|murmura|grita|acrescenta|resmunga)")
# after "leaves", "left" or "sai": an end, or a place, so "leaves the book on the table" does not count
_AWAY = (r"(?=\s*(?:[.,;:!?…]|$)|\s+(?:the (?:room|library|hall|house|tavern|inn|table|shop|office)|for\b|without\b|"
         r"quietly\b|d[ao]s? |de (?!trás)|para\b|pela\b|pelo\b|sem\b|correndo\b))")
_LEAVES = (r"(?:(?:leaves|left)" + _AWAY + r"|(?:sai|saiu)" + _AWAY +
           r"|(?:walks|walked|goes|went|heads|headed|storms|stormed|slips|slipped)\s+(?:away|off|out(?! of \w+ way)|home)|exits|departs|"
           r"disappears|says goodbye|said goodbye|waves goodbye|is gone|vai embora|foi embora|vai-se|se despede|"
           r"se despediu|despede-se|se afasta|afasta-se|se retira|retira-se|desaparece)")
_BYE = (r"(?:bye|goodbye|good bye|farewell|see you(?: later| tomorrow| soon)?|tchau|adeus|"
        r"até (?:logo|mais|amanhã|breve))")
_HELLO = r"(?:hello|hi|hey|good (?:morning|evening|night|afternoon)|oi|olá|ola|ei|bom dia|boa tarde|boa noite)"
# you do something to the person: they are here
_TO = r"(?:\s+(?:to|with|at|up to|next to|beside|a|à|ao|o|para|pra|com|the))"
_TALK = (r"\b(?:greet\w*|ask\w*|tell\w*|answer\w*|repl(?:y|ies|ied)|thank\w*|hug\w*|kiss\w*|approach\w*|"
         r"(?:talk|speak)\w*(?=\s+(?:to|with)\b)|say\w*(?:\s+(?:hi|hello|good morning|good night))?(?=\s+to\b)|"
         r"(?:wav|smil|nod|whisper|look)\w*(?=\s+(?:to|at)\b)|turn\w*(?=\s+to\b)|call\w*(?:\s+out)?(?=\s)|"
         r"(?:sit|sat|stand|stood|walk\w*)\w*(?=\s+(?:next to|beside|with|up to)\b)|"
         r"cumpriment\w+|pergunto|digo|falo|converso|respondo|aceno|sorrio|chamo|agradeço|abraço|beijo|sussurro|olho|"
         r"viro-me|me viro)" + _TO + r"{0,3}")
_NEAR = r"\b(?:me aproximo|aproximo-me|me sento|sento-me|me junto)(?:\s+(?:de|da|do|a|à|ao|ao lado|perto|com)){0,3}"
_ALONG = r"\b(?:with|together with|take|takes|bring|brings|com|junto com|ao lado de|levo|trago|leva)\b"


def _forms(names: list[str]) -> dict[str, str]:
    """The pattern of each name, as canon.people_in recognizes it (full name, or a part no one else has)."""
    out = {}
    for name, forms in canon.name_forms(names).items():
        out[name] = r"(?<!\w)(?:" + "|".join(re.escape(f) for f in sorted(forms, key=len, reverse=True)) + r")(?!\w)"
    return out


def _sentences(text: str):
    return (m.group(0) for m in _SENTENCE.finditer(text or ""))


def _narration(text: str) -> str:
    """The text without what is said aloud: names inside quotes are talk, not presence."""
    return _QUOTED.sub(" , ", text or "")


def _own_words(text: str) -> str:
    return "" if is_gm_message(text) else strip_thoughts(text).replace("*", "")


def _first(hits: dict[str, int]) -> list[str]:
    return sorted(hits, key=hits.get)


# ------------------------------------------------------------------ the player's message
def addressed(text: str, names: list[str]) -> list[str]:
    """Who the player speaks to (not who is only mentioned), in the order they are called."""
    text = _own_words(text)
    hits: dict[str, int] = {}
    quotes = [m for m in _QUOTED.finditer(text)]
    for name, who in _forms(names).items():
        found = []
        found += re.finditer(rf"(?:^\s*|[.!?…]\s+){who}\s*[,!?]", text, re.I)          # "Vesna, come here"
        found += re.finditer(rf"\b{_HELLO},?\s+{who}", text, re.I)                      # "Hi Vesna"
        for q in quotes:
            inside = q.group(0)[1:-1]
            if (re.search(rf"(?:^|[.!?…]\s*){who}\s*(?:[,!?]|$)", inside, re.I)
                    or re.search(rf",\s*{who}\s*(?:[.!?…]|$)", inside, re.I)):
                found.append(q)
        plain = _QUOTED.sub(lambda m: " " * len(m.group(0)), text)  # same length: positions stay comparable
        for s in _SENTENCE.finditer(plain):
            if _NEGATED.search(s.group(0)):
                continue
            m = (re.search(rf"{_TALK}\s+{who}", s.group(0), re.I) or re.search(rf"{_NEAR}\s+{who}", s.group(0), re.I))
            if m and not _PLANNED.search(s.group(0)[:m.start()]):
                found.append(s)
        if found:
            hits[name] = min(m.start() for m in found)
    return _first(hits)


def goodbyes(text: str, names: list[str]) -> list[str]:
    """Who the player says goodbye to."""
    text = _own_words(text)
    out = []
    for name, who in _forms(names).items():
        if (re.search(rf"\b{_BYE},?\s+{who}", text, re.I)
                or re.search(rf"\b(?:say\w*|said|wav\w*) goodbye to {who}", text, re.I)
                or re.search(rf"\bme despeç?ç?o d[aeo]\s+{who}", text, re.I)):
            out.append(name)
    return out


def companions(text: str, names: list[str]) -> list[str]:
    """Who the player takes along when moving ("I go to the library with Vesna")."""
    out = []
    forms = _forms(names)
    for sentence in _sentences(_narration(_own_words(text))):
        if _NEGATED.search(sentence) or not re.search(GOING, sentence, re.I):
            continue
        along = re.search(_ALONG, sentence, re.I)
        for name, who in forms.items():
            if ((along and re.search(who, sentence[along.end():], re.I))
                    or re.search(rf"{who}\s+(?:and I|e eu)\b", sentence, re.I)):
                out.append(name)
    return out


# ------------------------------------------------------------------ the story
def _story_hits(text: str, names: list[str], verbs: str) -> dict[str, int]:
    """name -> where it last does one of these verbs outside quotes."""
    plain = _narration(text)
    hits: dict[str, int] = {}
    forms = _forms(names)
    for s in _SENTENCE.finditer(plain):
        sentence = s.group(0)
        if _NEGATED.search(sentence):
            continue
        for name, who in forms.items():
            # "Vesna smiles", "Vesna stands up and leaves"
            for m in re.finditer(rf"{who}(?:{_ADVERBS}|\s[^,;.!?]{{0,30}}?\s(?:and|then|e|depois)){_ADVERBS}\s+{verbs}(?!\w)",
                                 sentence, re.I):
                before = sentence[:m.start()]
                gap = m.group(0)[len(re.match(who, m.group(0), re.I).group(0)):]
                if _ONLY_TALK.search(before) or re.search(r"\b(?:of|de|da|do)\s+$", before, re.I):
                    continue
                if re.search(r"\b(?:as|while|enquanto|quando)\b", gap, re.I) or any(
                        re.search(other, gap, re.I) for n, other in forms.items() if n != name):
                    continue
                hits[name] = max(hits.get(name, 0), s.start() + m.start())
    return hits


def acting(text: str, names: list[str]) -> tuple[list[str], str]:
    """(who acts or speaks in a story text, most recently first; who spoke last)."""
    text = text or ""
    acted = _story_hits(text, names, _ACTS)
    spoke: dict[str, int] = {}
    for name, who in _forms(names).items():
        marks = [*re.finditer(rf"(?m)^[ \t]*\**{who}\**[ \t]*:", text, re.I),             # "Vesna: ..."
                 *re.finditer(rf"[\"”»]\s*,?\s*{_SPEAKS}\s+{who}", text, re.I),           # '"...," says Vesna'
                 *re.finditer(rf"{who}{_ADVERBS}\s+{_SPEAKS}\s*[,:]?\s*[\"“«]", text, re.I)]
        if marks:
            spoke[name] = max(m.start() for m in marks)
        shown = [m.start() for m in re.finditer(rf"\[\[\s*show\s*:\s*{who}", text, re.I)]
        every = [*shown, *([spoke[name]] if name in spoke else []), *([acted[name]] if name in acted else [])]
        if every:
            acted[name] = max(every)
    for name, at in acted.items():  # someone acting in a paragraph with speech is the one talking
        end = text.find("\n", at)
        if name not in spoke and _QUOTED.search(text[at:end if end > 0 else len(text)]):
            spoke[name] = at
    order = sorted(acted, key=acted.get, reverse=True)
    last = max(spoke, key=spoke.get) if spoke else (order[0] if order else "")
    return order, last


def leaving(text: str, names: list[str]) -> list[str]:
    return list(_story_hits(text, names, _LEAVES))


# ------------------------------------------------------------------ the list
def normalize(raw) -> dict:
    raw = raw if isinstance(raw, dict) else {}

    def names(key):
        return [str(n)[:80] for n in raw.get(key) or [] if str(n).strip()][:40] if isinstance(raw.get(key), list) else []

    fixed = raw.get("fixed") if isinstance(raw.get("fixed"), dict) else {}
    return {"here": names("here"), "out": names("out"), "called": names("called"), "spoke": str(raw.get("spoke") or "")[:80],
            "fixed": {str(k)[:80]: bool(v) for k, v in list(fixed.items())[:40]},
            "agenda": names("agenda"),
            "at": [str(x)[:80] for x in raw["at"][:3]] if isinstance(raw.get("at"), list) else []}


def start(text: str, names: list[str]) -> dict:
    """A game with no list yet: the opening (new game) or the last reply (old game) passes the story rule."""
    order, spoke = acting(text, names)
    gone = leaving(text, names)
    return normalize({"here": [n for n in order if n not in gone], "spoke": spoke})


def apply_player(present: dict, text: str, names: list[str], places: list[dict], moved: str | None = None,
                 skipped: bool = False) -> dict:
    """The player's message, applied before the prompt is built. `moved`: the place they went to."""
    sc = normalize(present)
    called = addressed(text, names)
    if skipped:
        sc.update(here=[], out=[], spoke="", agenda=[], at=[])  # time skipped: the schedule looks again
    elif moved:
        along = companions(text, names)
        bye = goodbyes(text, names)
        called = [n for n in called if n not in bye]
        sc.update(here=[n for n in dict.fromkeys(along)], out=[], spoke="", agenda=[])
    called = [n for n in called if n not in sc["out"]]
    sc["here"] = called + [n for n in sc["here"] if n not in called]
    sc["agenda"] = [n for n in sc["agenda"] if n not in called]  # you spoke to them: no longer only scheduled
    sc["called"] = called
    return sc


def apply_reply(present: dict, user_text: str, reply: str, names: list[str]) -> dict:
    """The reply: who acted or spoke enters, who left (or got your goodbye) is out."""
    sc = normalize(present)
    order, spoke = acting(reply, names)
    gone = set(leaving(reply, names)) | set(leaving(_own_words(user_text), names)) | set(goodbyes(user_text, names))
    came = [n for n in order if n not in gone and n not in sc["out"]]
    sc["here"] = came + [n for n in sc["here"] if n not in came and n not in gone]
    sc["spoke"] = spoke if spoke in sc["here"] else (sc["spoke"] if sc["spoke"] in sc["here"] else "")
    sc["agenda"] = [n for n in sc["agenda"] if n in sc["here"]]
    sc["fixed"] = {}
    return sc


def edit(present: dict, add: str | None = None, remove: str | None = None) -> dict:
    """The player's correction on the "In the scene" line: the strongest word."""
    sc = normalize(present)
    sc["agenda"] = [n for n in sc["agenda"] if n not in (add, remove)]
    if add:
        sc["here"] = [add] + [n for n in sc["here"] if n != add]
        sc["out"] = [n for n in sc["out"] if n != add]
        sc["fixed"][add] = True
    if remove:
        sc["here"] = [n for n in sc["here"] if n != remove]
        sc["out"] = [n for n in sc["out"] if n != remove] + [remove]
        sc["fixed"][remove] = False
    return sc


def reapply(present: dict, fixed: dict) -> dict:
    """Corrections made after a reply that is being written again."""
    sc = normalize(present)
    for name, there in (fixed or {}).items():
        sc = edit(sc, add=name) if there else edit(sc, remove=name)
    return sc


def answers(present: dict) -> str:
    """Who you called; otherwise who spoke last."""
    here = present.get("here") or []
    for name in [*(present.get("called") or []), present.get("spoke") or ""]:
        if name in here:
            return name
    return here[0] if here else ""


def moved_to(places: list[dict], text: str, location: str) -> str | None:
    there = destination(places or [], _own_words(text))
    return there if there and there != location else None


def enabled(settings: dict, scenario: dict, npcs: list[dict]) -> bool:
    """Off in cards with a single character: they are always there."""
    return bool(settings.get("scene_director", True)) and scenario.get("mode") != "character" and len(npcs) > 1


def people(present: dict, npcs: list[dict]) -> list[dict]:
    """The characters here, the one who answers first, then the most recently active. Hidden ones never."""
    by = {n["name"]: n for n in npcs if n.get("active", True)}
    here = [n for n in present.get("here") or [] if n in by]
    first = answers({**present, "here": here})
    return [by[n] for n in sorted(here, key=lambda n: n != first)]


# ------------------------------------------------------------------ the card's schedules
def normalize_schedule(raw) -> list[dict]:
    """A character's rows: where they are, on which days and parts of the day (empty = always)."""
    out = []
    for r in raw if isinstance(raw, list) else []:
        if not isinstance(r, dict) or not str(r.get("place") or "").strip():
            continue
        days = r.get("days") if isinstance(r.get("days"), list) else []
        parts = r.get("parts") if isinstance(r.get("parts"), list) else []
        out.append({"place": truncate(str(r["place"]).strip(), 80),
                    "days": [truncate(str(d).strip(), 24) for d in days if str(d).strip()][:14],
                    "parts": [p for p in DAY_PARTS if p in parts],
                    "from_day": max(0, as_int(r.get("from_day") or 0))})
        if len(out) == SCHEDULE_ROWS:
            break
    return out


def when(cal: dict, state: dict) -> tuple[int, str, str]:
    """(story day from 1, week day, part of the day); the last two are empty without a calendar."""
    day = worldtime.day_number({"calendar": cal}, state)
    if not (cal.get("enabled") and cal.get("months")):
        return day, "", ""
    now = worldtime.now(cal, worldtime.clock_of(state))
    return day, cal["weekdays"][now["weekday"]], worldtime.part_of_day(cal, now["hour"])


def scheduled(card_npcs: list[dict], npcs: list[dict], places: list[dict], location: str, cal: dict, state: dict) -> list[str]:
    """Who the card puts where the player is, now: those you know first, then by relationship and card order.
    A character's first row that matches the day and the time is where they are."""
    here = find_place(places or [], location)
    if not here:
        return []
    day, weekday, part = when(cal or {}, state)
    by = {n["name"].lower(): n for n in npcs if n.get("active", True)}
    due = []
    for card in card_npcs or []:
        npc = by.get(str(card.get("name") or "").lower())
        if not npc:
            continue
        for r in card.get("schedule") or []:
            if (r.get("from_day") or 0) > day or (r.get("days") and weekday not in r["days"]) or (
                    r.get("parts") and part not in r["parts"]):
                continue
            there = find_place(places, r.get("place") or "")
            if there and there["name"] == here["name"]:
                due.append(npc)
            break
    due.sort(key=lambda n: (not n.get("met", True), -int(n.get("relationship") or 0)))  # stable: card order
    return [n["name"] for n in due]


def apply_schedule(present: dict, due: list[str], at: list[str]) -> dict:
    """Only when `at` ([place, day, part]) changed: whoever was here only by schedule and is no longer due leaves
    with the part of the day, and one new person who is due arrives."""
    sc = normalize(present)
    if sc["at"] == at:
        return sc
    if sc["at"] and sc["at"][1:] != at[1:]:
        gone = {n for n in sc["agenda"] if n not in due}
        sc["here"] = [n for n in sc["here"] if n not in gone]
        sc["agenda"] = [n for n in sc["agenda"] if n not in gone]
    new = next((n for n in due if n not in sc["here"] and n not in sc["out"]), None)
    if new:
        sc["here"].append(new)
        sc["agenda"].append(new)
    sc["at"] = at
    return sc


# ------------------------------------------------------------------ the prompt
LOOKS_CHARS = 170


_SHE = re.compile(r"(?<!\w)(?:she|her|hers|woman|girl|female|ela|dela|mulher)(?!\w)", re.I)
_HE = re.compile(r"(?<!\w)(?:he|him|his|man|boy|male|ele|dele|homem)(?!\w)", re.I)


def pronouns(npc: dict) -> str:
    """" [she]" or " [he]" when what the card says about them clearly points one way: a small model drifts."""
    about = " ".join(str(x) for x in (npc.get("description"), npc.get("personality"), npc.get("speech_style"),
                                      (npc.get("appearance") or {}).get("extra")) if x)
    she, he = len(_SHE.findall(about)), len(_HE.findall(about))
    if she and she >= 3 * he:
        return " [she]"
    if he and he >= 3 * she:
        return " [he]"
    return ""


_WOMAN = re.compile(r"(?<!\w)(?:female|woman|girl|daughter|mulher|garota|menina|moça|filha|feminin[oa]|she/her|ela)(?!\w)", re.I)
_MAN = re.compile(r"(?<!\w)(?:male|man|boy|son|homem|garoto|menino|rapaz|filho|masculino|he/him|ele)(?!\w)", re.I)
_GENDER_FIELDS = ("gender", "sex", "pronouns", "gênero", "genero", "sexo", "pronomes")


def player_line(state: dict, name: str) -> str:
    """What to call the player's character when somebody talks about them, if their sheet says."""
    player = state.get("player") or {}
    sheet = {str(k).strip().lower(): str(v) for k, v in {**player, **(state.get("card_status") or {})}.items() if v}
    told = " ".join(sheet[k] for k in _GENDER_FIELDS if k in sheet)
    if not told:  # else what the character's own description calls them, when it only points one way
        told = " ".join(str(player.get(k) or "") for k in ("description", "traits", "race", "class"))
    woman, man = bool(_WOMAN.search(told)), bool(_MAN.search(told))
    if woman == man:
        return ""
    kind, words = ("woman", "she and her") if woman else ("man", "he and him")
    return f"- {name or 'The player character'} is a {kind}: whoever speaks of {name or 'them'} says {words}."


def block(here: list[dict], rep_log: list[dict], lore: list[dict]) -> str:
    """"## In the scene": attitude by level, the last thing between you, and a short profile for those the model has
    not been told about (not in the fixed part, and no lorebook entry of theirs this turn)."""
    if not here:
        return ""
    known = " \n ".join(f"{e.get('name', '')} {' '.join(e.get('keys') or [])}" for e in lore)

    def entry(npc: dict, first: bool, profile: bool) -> str:
        value = int(npc.get("relationship") or 0)
        label, effect = reputation.level(value)
        line = f"- {npc['name']}{pronouns(npc)}{' (answers now)' if first else ''}: {label}, {value:+d}: {effect}."
        last = next((e for e in reversed(rep_log or []) if str(e.get("npc", "")).lower() == npc["name"].lower()), None)
        if last:
            line += f" Last between you: {reputation.event_label(last.get('event', ''))}."
        looks = appearance_line(npc.get("appearance") or {})
        if looks:  # short and never cut: a small model invents the clothes it is not told
            line += f" Looks (keep exactly): {truncate(looks, LOOKS_CHARS)}."
        if npc.get("stranger"):  # brought by the schedule, never met
            line += " You do not know each other yet."
        if npc.get("goal"):
            line += f" Wants: {truncate(str(npc['goal']).rstrip('. '), GOAL_CHARS)}."
        if profile and not npc.get("in_prompt", True) and not canon.people_in(known, [npc["name"]]):
            about = " ".join(x for x in (npc.get("description"), npc.get("personality") and f"Personality: {npc['personality']}",
                                         npc.get("speech_style") and f"Speech: {npc['speech_style']}") if x)
            if about.strip():
                line += "\n  " + truncate(" ".join(about.split()), PROFILE_CHARS)
        return line

    def render(detailed: int, profiles: int) -> str:
        lines = [entry(n, i == 0, i < profiles) for i, n in enumerate(here[:detailed])]
        rest = [n["name"] for n in here[detailed:]]
        if rest:
            lines.append("- Also here: " + ", ".join(rest))
        return ("## In the scene (decided by the app)\n" + "\n".join(lines)
                + "\nDo not bring in other named characters unless the story clearly calls for it.")

    detailed = profiles = min(DETAILED, len(here))
    text = render(detailed, profiles)
    while estimate_tokens(text) > BLOCK_TOKENS and (profiles or detailed):  # profiles go first, then attitudes
        if profiles:
            profiles -= 1
        else:
            detailed -= 1
        text = render(detailed, profiles)
    return truncate(text, BLOCK_TOKENS * 3)
