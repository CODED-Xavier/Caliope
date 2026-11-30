"""Code measures the fight (M6 piece 3): before the AI narrates, the app compares the two fighters and says what
happens. The player still chooses every action.

A card's stats may carry a Combat area (`card_stats["combat"]`, app/cardstats.py); what it leaves empty is guessed
from the stats' names. A game's style is `state["fight_style"]`, else the card's: "free" changes nothing here.
"challenging" and "dice" share the gap, the fewest exchanges and the strain; in "dice" each attack is rolled
(CHANCE, plus BONUS for a technique or trick and for going all out) instead of building an opening.

Three axes (strength, speed, durability), each with sources: a grade ladder, maybe a tier ladder and a talent number.
    gap = grade steps + half the tier steps, plus 1 for a talent difference of 4 or more
The largest gap against the player sets the **opening** their attacks must build before one lands, and the fewest
exchanges the fight lasts. All-out attacks add **strain**; at 3 the player is tired for the rest of the fight.

The fight lives in `state["fight"]` (app/fights.py) with opening, need, minimum, strain, tired, released, verdict
(in "dice" the verdict also keeps the roll and the chance). It changes before the reply, so the engine's snapshot on
the player's message undoes it; regenerate writes the reply again and keeps the same die.
"""
from __future__ import annotations

import random
import re

from . import arsenal, cardstats, fights
from .cardstats import AXES, COMBAT_LEVELS
from .statusbook import GRADES
from .writing import is_gm_message, strip_thoughts

NEED = {"equal": 1, "advantage": 3, "far": 5, "absolute": 0}  # absolute: never opens
MINIMUM = {"equal": 3, "advantage": 3, "far": 5, "absolute": 0}
STRAIN_LIMIT = 3
CHANCE = {"equal": 65, "advantage": 40, "far": 15, "absolute": 0}  # dice: percent for an attack to land
BONUS = 10

WORDS = {
    "all_out": ["all out", "all-out", "with everything", "everything i have", "everything i've got", "full power",
                "full force", "full strength", "no holding back", "not holding back", "without holding back",
                "com tudo", "tudo o que tenho", "força total", "poder total", "sem me conter", "sem me segurar"],
    "holding_back": ["holding back", "hold back", "holds back", "pull my blow", "pull the blow", "me contendo",
                     "contenho", "me segurando", "pegando leve", "pego leve"],
    "tricks": ["feint", "distract", "trick", "terrain", "ambush", "bait", "throw sand", "finta", "distraio",
               "truque", "terreno", "emboscada", "isca"],
}


# ------------------------------------------------------------------ the card
def _stats(scenario: dict) -> dict:
    return cardstats.normalize((scenario or {}).get("card_stats"))


def style(scenario: dict, state: dict) -> str:
    stats = _stats(scenario)
    if not stats:
        return "free"
    chosen = (state or {}).get("fight_style") or (stats.get("combat") or {}).get("style")
    return chosen if chosen in cardstats.STYLES else "free"


def active(scenario: dict, state: dict) -> bool:
    """The app measures the fight (any style but Free)."""
    return style(scenario, state) != "free"


def held_rules(scenario: dict, state: dict) -> set[str]:
    """Rule sets (lower case) whose text is not sent: the app applies them itself."""
    if not active(scenario, state):
        return set()
    return {n.lower() for n in (_stats(scenario).get("combat") or {}).get("held_rules", [])}


def _is_grades(stat: dict) -> bool:
    return stat["kind"] == "ladder" and bool(stat["rungs"]) and all(r in GRADES for r in stat["rungs"])


def _named(stats: list[dict], pattern: str) -> dict | None:
    return next((s for s in stats if re.search(pattern, s["name"], re.I)), None)


def _guess(stats: dict) -> dict[str, list[dict]]:
    """A first guess of each axis' sources, from the stats' names and their per_tier lists."""
    all_stats = stats.get("stats", [])
    grades = [s for s in all_stats if _is_grades(s)]
    tiers = [s for s in all_stats if s["kind"] == "ladder" and s["rungs"] and not _is_grades(s)]
    numbers = [s for s in all_stats if s["kind"] == "number"]

    def tier_of(grade: dict, words: str) -> str:
        keys = {k.lower() for k in grade.get("per_tier", {})}
        linked = next((t for t in tiers if keys & {r.lower() for r in t["rungs"]}), None) or _named(tiers, words)
        return linked["name"] if linked else ""

    def source(grade: dict, tier_words: str, talent_words: str, magic: bool = False) -> dict:
        talent = _named(numbers, talent_words) if talent_words else None
        return {"stat": grade["name"], "tier": tier_of(grade, tier_words),
                "talent": talent["name"] if talent else "", "magic": magic}

    martial, arcane = r"sword|aura|martial|knight|weapon|espada", r"magic|circle|arcane|magia"
    body = _named(grades, r"body|strength|physi|might|corpo|força")
    mana = _named(grades, r"mana|magic|ether|arcan|magia")
    speed = _named(grades, r"speed|agility|dexterity|velocidade|agilidade") or body
    tough = _named(grades, r"durability|vitality|endurance|constitution|resist|vigor") or body
    strength = [source(body, martial, r"martial|combat|strength|marcial")] if body else []
    if mana:
        strength.append(source(mana, arcane, r"^magic|arcane|magia", magic=True))
    return {"strength": strength,
            "speed": [source(speed, martial, r"martial|agility|speed|marcial")] if speed else [],
            "durability": [source(tough, martial, "")] if tough else []}


def area(stats: dict) -> dict:
    """The card's Combat area with the empty parts filled in."""
    base = stats.get("combat") or cardstats._combat({}, {})
    axes = base["axes"]
    if not all(axes[a] for a in AXES):
        guess = _guess(stats)
        axes = {a: axes[a] or guess[a] for a in AXES}
    return {**base, "axes": axes, "words": {k: base["words"][k] or WORDS[k] for k in WORDS}}


# ------------------------------------------------------------------ what each fighter has
def _rung_in(rungs: list[str], text: str) -> str:
    """The first rung written in the text ('Expert Mid' counts as 'Expert (Mid)')."""
    best = None
    for rung in rungs:
        parts = re.findall(r"[^\W_]+", rung)
        if not parts:
            continue
        pattern = r"(?<![\w-])" + r"[\s()\-]*".join(map(re.escape, parts)) + r"(?![\w+])"
        m = re.search(pattern, text or "", re.I)
        if m and (best is None or (m.start(), -len(rung)) < best[:2]):
            best = (m.start(), -len(rung), rung)
    return best[2] if best else ""


def _plain(stat: dict, value: str) -> str:
    """'D+ [20/100]' -> the rung 'D+'; a number stat's value -> its digits; '' when it is neither."""
    text = re.sub(r"\s*\[[^\]]*\]\s*$", "", str(value or "")).strip()
    if stat["kind"] == "number":
        m = re.search(r"-?\d+", text)
        return m.group(0) if m else ""
    return next((r for r in stat["rungs"] if r.lower() == text.lower()), "")


def read_values(stats: dict, text: str) -> dict[str, str]:
    """What a description says: tier rungs, and 'Name: value' for grades and talents."""
    out: dict[str, str] = {}
    for s in stats.get("stats", []):
        written = re.search(rf"(?<!\w){re.escape(s['name'])}\s*[:=]\s*([A-Z]{{1,3}}[+-]?|\d+)(?![\w+])", text or "", re.I)
        value = _plain(s, written[1]) if written else ""
        if not value and s["kind"] == "ladder" and not _is_grades(s):
            value = _rung_in(s["rungs"], text)
        if value:
            out[s["name"]] = value
    return out


def player_values(stats: dict, state: dict, tired: bool = False) -> dict[str, str]:
    """The player's sheet. A tier may sit in the field named like its group. Tired: every grade one step lower."""
    sheet = {str(k).lower(): str(v) for k, v in ((state or {}).get("card_status") or {}).items()}
    out: dict[str, str] = {}
    for s in stats.get("stats", []):
        field = sheet.get(s["name"].lower(), "")
        value = _plain(s, field)
        if not value and s["kind"] == "ladder" and not _is_grades(s):
            value = _rung_in(s["rungs"], field or sheet.get(s["group"].lower(), ""))
        if value:
            if tired and _is_grades(s):
                value = s["rungs"][max(0, s["rungs"].index(value) - 1)]
            out[s["name"]] = value
    return out


def fill_grades(stats: dict, values: dict) -> dict[str, str]:
    """An opponent's missing grades, from the grade stat's `per_tier` (used for nothing else)."""
    out = dict(values)
    known = {str(v).lower() for v in values.values()}
    for s in stats.get("stats", []):
        if s["name"] in out:
            continue
        grade = next((g for tier, g in s.get("per_tier", {}).items() if tier.lower() in known), "")
        if grade and (value := _plain(s, grade)):
            out[s["name"]] = value
    return out


# ------------------------------------------------------------------ the comparison
def _side(by_name: dict, source: dict, values: dict) -> dict:
    def step(name):
        s = by_name.get(name)
        if not s or name not in values:
            return None
        if s["kind"] == "number":
            return int(values[name])
        return s["rungs"].index(values[name]) if values[name] in s["rungs"] else None

    return {"source": source, "grade": step(source["stat"]), "tier": step(source["tier"]), "talent": step(source["talent"])}


def _best(by_name: dict, sources: list[dict], values: dict, magic: bool = False) -> dict | None:
    sides = [_side(by_name, s, values) for s in sources]
    sides = [s for s in sides if any(s[k] is not None for k in ("grade", "tier", "talent"))]
    if magic:
        sides = [s for s in sides if s["source"]["magic"]] or sides

    def worth(s):
        tier = by_name.get(s["source"]["tier"])
        share = s["tier"] / max(1, len(tier["rungs"]) - 1) if tier and s["tier"] is not None else -1
        return tuple(-1 if s[k] is None else s[k] for k in ("grade", "talent")) + (share,)

    return max(sides, key=worth) if sides else None


def _gap(them: dict | None, me: dict | None) -> tuple[float, bool]:
    """(how far `them` is above `me`, whether anything could be compared). A part one side lacks counts as equal."""
    gap, known = 0.0, False
    if not them or not me:
        return gap, known
    if them["grade"] is not None and me["grade"] is not None:
        gap, known = gap + them["grade"] - me["grade"], True
    if them["tier"] is not None and me["tier"] is not None and them["source"]["tier"] == me["source"]["tier"]:
        gap, known = gap + (them["tier"] - me["tier"]) / 2, True  # steps of two different ladders say nothing
    if them["talent"] is not None and me["talent"] is not None:
        diff = them["talent"] - me["talent"]
        gap, known = gap + ((diff > 0) - (diff < 0) if abs(diff) >= 4 else 0), True
    return gap, known


def level_of_gap(gap: float) -> str:
    return "equal" if gap < 1 else "advantage" if gap < 3 else "far" if gap < 6 else "absolute"


def compare(stats: dict, mine: dict, theirs: dict, magic: bool = False) -> dict[str, dict]:
    """Per axis: the gap against the player, its level, and each fighter's best source."""
    by_name = {s["name"]: s for s in stats.get("stats", [])}
    out = {}
    for axis, sources in area(stats)["axes"].items():
        me = _best(by_name, sources, mine, magic and axis == "strength")
        them = _best(by_name, sources, theirs)
        gap, known = _gap(them, me)
        out[axis] = {"gap": gap, "level": level_of_gap(gap), "edge": gap <= -1, "known": known, "mine": me, "theirs": them}
    return out


def worst(rows: dict) -> str:
    """The largest gap against the player: it sets the opening and the minimum."""
    return max((r["level"] for r in rows.values()), key=COMBAT_LEVELS.index, default="equal")


SEVERITY = ("barely hurts", "hurts", "severe", "critical")


def _severity(attack: dict | None, defence: dict | None) -> int:
    """How bad a blow is: the attacker's strength against the defender's durability."""
    x = _gap(attack, defence)[0]
    return 3 if x >= 3 else 2 if x >= 1 else 1 if x > -1 else 0


# ------------------------------------------------------------------ the player's words
_EN = r"attack|strike|slash|stab|punch|kick|lunge|thrust|slice|jab|elbow|hit"
# a blow only "at" someone, unless a fight is already on
_EN_AT = r"cut|throw|cast|fire|charge|swing|hurl|unleash|smash|blast|slam|crush|tackle|shoot"
_PT = (r"ataco|ataca|golpeio|golpeia|esfaqueio|esfaqueia|apunhalo|apunhala|esmurro|esmurra|chuto|chuta|"
       r"(?:invisto|avanço|disparo) contra|atiro em|"
       r"(?:dou|desfiro|solto|acerto|lanço) (?:um |uma )?(?:soco|chute|golpe|corte|estocada|cabeçada)")
_PT_AT = r"corto|acerto|lanço|disparo|atiro|golpe"
_VERB = re.compile(rf"(?<![\w'-])(?:(?P<sure>(?:{_EN})(?:s|es)?|{_PT})|(?P<loose>(?:{_EN_AT})(?:s|es)?|{_PT_AT}))(?![\w'-])", re.I)
# what may stand before the verb: the start of a phrase, "I", "and"… ("her attack", "will not strike" do not count)
_BEFORE = re.compile(r"(?:^|[,:—-]|(?<![\w'])(?:i|i'll|and|then|before|while|eu|e|então))\s*"
                     r"(?:(?:[a-z]+ly|then|just|now|again|will|try to|trying to|rush to|move to|step in to|go to|"
                     r"rapidamente|tento)\s+)*$", re.I)
_NOT_A_BLOW = re.compile(r"\s+(?:up|off|on|it off|a (?:pose|deal|chord|conversation|bargain)|the (?:books|road|hay|gym)|"
                         r"[\w']+ an? (?:glance|look|smile|grin|wink))(?!\w)", re.I)
_ONLY_ASKED = re.compile(r"[^.!?;\n]*\?|(?<![\w'])(?:if|should|se|devo)\s+(?:i|eu)(?!\w)[^.!?;,\n]*", re.I)  # not a deed
_QUIT = re.compile(r"(?<![\w'])(?:i\s+(?:then\s+)?(?:yield|surrender|give up|flee|run away|retreat|forfeit|stop fighting|"
                   r"lower my (?:sword|blade|weapon|fists))|(?<!não )(?<!nunca )(?:me rendo|desisto|fujo|paro de lutar|"
                   r"abaixo (?:a|minha) (?:espada|arma|lâmina)))(?!\w)", re.I)
_OVERRIDE = re.compile(r"\[\s*override\s*:([^\]]*)\]", re.I)
_HIT = re.compile(r"hit|land|strik|connect|wound|cut|pierc|break|attack|blow|slash|acert|ating|golpe|corta|fere|ataque", re.I)
_MAGIC = re.compile(r"(?<![^\W\d_])(?:casts?|casting|spells?|magic\w*|mana|\d-circle|fireball|arcane|ether|"
                    r"feitiços?|magia|conjuro)(?!\w)", re.I)


def _has(text: str, phrases: list[str], inflect: bool = False) -> bool:
    end = r"(?:s|es|ed|ing)?(?!\w)" if inflect else r"(?!\w)"
    return any(re.search(rf"(?<!\w){re.escape(p.lower())}{end}", text) for p in phrases)


def _attacks(text: str, started: bool) -> bool:
    for phrase in re.split(r"[.!?;\n*()]+", _ONLY_ASKED.sub(" ", text)):
        for m in _VERB.finditer(phrase):
            rest = phrase[m.end():]
            if m["loose"] and not started and not re.search(r"(?<!\w)(?:at|against|towards?|em|contra)(?!\w)", rest, re.I):
                continue
            if not _NOT_A_BLOW.match(rest) and _BEFORE.search(phrase[: m.start()].rstrip() + " "):
                return True
    return False


def read_message(text: str, started: bool, words: dict | None = None) -> dict[str, bool]:
    """What the player's message does. `started`: a fight is already on."""
    words = words or WORDS
    said = strip_thoughts(text)
    override = any(_HIT.search(m[1]) for m in _OVERRIDE.finditer(said))
    said = _OVERRIDE.sub(" ", said)
    technique = bool(arsenal.player_moves(said))
    acted = re.sub(r'"[^"\n]*"|“[^”\n]*”|「[^」\n]*」|\[[^\]\n]*\]', " ", said)  # speech and names are not deeds
    low = acted.lower()
    all_out = _has(low, words["all_out"])
    for phrase in words["all_out"]:  # "no holding back" is not holding back
        low = low.replace(phrase.lower(), " ")
    return {"attack": _attacks(acted, started), "technique": technique, "override": override,
            "trick": _has(low, words["tricks"], inflect=True), "all_out": all_out,
            "holding_back": _has(low, words["holding_back"]), "quit": bool(_QUIT.search(acted)),
            "magic": bool(_MAGIC.search(said))}


TITLES = ("the", "duke", "duchess", "lady", "lord", "sir", "dame", "professor", "instructor", "captain", "saint",
          "prince", "princess", "king", "queen", "o", "a")


def named_opponent(text: str, npcs: list[dict]) -> str:
    """The first character the message names (full or first name)."""
    said = strip_thoughts(text)
    found = None
    for n in npcs:
        name = str(n.get("name") or "").strip()
        if not name or not n.get("active", True):
            continue
        words = name.split()
        while len(words) > 1 and words[0].lower() in TITLES:
            words = words[1:]
        first = words[0]
        for form in (name, first if len(first) >= 3 and first.lower() not in TITLES else name):
            m = re.search(rf"(?<!\w){re.escape(form)}(?!\w)", said, re.I)
            if m and (found is None or m.start() < found[0]):
                found = (m.start(), name)
    return found[1] if found else ""


# ------------------------------------------------------------------ the turn
def _opponent_values(stats: dict, state: dict, npcs: list[dict], name: str) -> dict:
    """Read once from the opponent's description, then remembered by the game."""
    kept = (state.get("fight_values") or {}).get(name)
    if kept is not None:
        return kept
    npc = next((n for n in npcs if str(n.get("name", "")).lower() == name.lower()), None)
    if npc is None:
        return {}
    values = read_values(stats, f"{npc.get('description', '')}\n{npc.get('personality', '')}")
    state["fight_values"] = {**(state.get("fight_values") or {}), name: values}
    return values


def _rows(stats: dict, state: dict, theirs: dict, magic: bool = False) -> dict:
    tired = bool((state.get("fight") or {}).get("tired"))
    return compare(stats, player_values(stats, state, tired), fill_grades(stats, theirs), magic)


def turn(scenario: dict, state: dict, npcs: list[dict], text: str,
         rng: random.Random | None = None) -> tuple[bool, str]:
    """One of the player's messages in a measured style, before the reply. Changes `state`; returns
    (changed, the line of a fight that went quiet and faded out). `rng` throws the die of the Dice style."""
    if not active(scenario, state) or is_gm_message(text):
        return False, ""
    stats = _stats(scenario)
    f = state.get("fight") or {}
    going = bool(f.get("active"))
    got = read_message(text, going, area(stats)["words"])
    if not going:
        name = named_opponent(text, npcs) if got["attack"] or got["technique"] or got["override"] else ""
        if not name:
            return False, ""
        fights.start(state, name, "spar")
        f = state["fight"]
        f["by_app"] = True  # the Aedo's own tag may still say what kind of fight it is

    theirs = _opponent_values(stats, state, npcs, f.get("opponent", ""))
    rows = _rows(stats, state, theirs, got["magic"])
    level = worst(rows)
    need = NEED[level]
    acted = got["attack"] or got["technique"] or got["trick"] or got["override"]

    if going:  # the fight's first message is its first exchange already
        if acted or fights.FIGHTING.search(text):
            f["exchanges"], f["quiet"] = int(f.get("exchanges", 0)) + 1, 0
        else:
            f["quiet"] = int(f.get("quiet", 0)) + 1
            if f["quiet"] >= fights.QUIET_LIMIT:
                return True, fights.drop(state)

    cunning = got["technique"] or got["trick"]
    counts = bool(need) and (cunning or (got["attack"] and level != "far"))  # an attack that can get somewhere
    all_out = got["all_out"] and counts
    opening = int(f.get("opening", 0))
    hit, die = "", {}
    if style(scenario, state) == "dice":  # the opening is left as it is
        if got["override"]:
            hit = "lands"
        elif got["attack"] or cunning:
            chance = CHANCE[level] + BONUS * (bool(cunning) + all_out) if counts else 0
            die = {"chance": chance}
            if chance:
                die["roll"] = (rng or random).randint(1, 100)
            hit = "lands" if die.get("roll", 101) <= chance else "blocked"
    else:
        gain = (2 if cunning else 1) + (1 if all_out else 0) if counts else 0
        opening += gain
        if got["override"]:
            hit = "lands"  # whatever the gap; the opening stays as it was
        elif gain and opening >= need:
            hit, opening = "lands", 0
        elif acted:
            hit = "blocked"

    strain = int(f.get("strain", 0)) + (1 if all_out else 0) - (1 if got["holding_back"] else 0)
    strain = max(0, min(STRAIN_LIMIT, strain))
    sev = _severity(rows["strength"]["mine"], rows["durability"]["theirs"])
    if got["override"]:
        sev = max(sev, 1)
    if got["holding_back"]:
        sev = max(0, sev - 1)
    f.update(opening=opening, need=need, minimum=MINIMUM[level], strain=strain,
             tired=bool(f.get("tired")) or strain >= STRAIN_LIMIT,
             released=got["quit"] or (bool(f.get("released")) and not acted),
             magic=got["magic"], verdict={"hit": hit, "severity": SEVERITY[sev], "light": got["holding_back"], **die})
    return True, ""


def may_end(scenario: dict, state: dict) -> bool:
    """Whether the Aedo's end tag is accepted now."""
    f = state.get("fight") or {}
    if not active(scenario, state) or not f.get("active"):
        return True
    return bool(f.get("released")) or int(f.get("exchanges", 1)) >= int(f.get("minimum", MINIMUM["equal"]))


# ------------------------------------------------------------------ what the AI is told
AGAINST = {"equal": "equal", "advantage": "the opponent is better", "far": "the opponent is far above",
           "absolute": "the opponent is beyond them"}
OVERALL = {"equal": "Blows are traded and contested.",
           "advantage": "The opponent has a clear edge, but the player can compete.",
           "far": "Only a technique or a trick can threaten the opponent.",
           "absolute": "The player's attacks cannot change anything: they can only endure, flee or change the situation."}


def level_text(stat: dict, value: str) -> str:
    """The prompt of the level this value is in ('' when the card wrote none)."""
    def at(x) -> int | None:
        if stat["kind"] == "number":
            m = re.search(r"-?\d+", str(x))
            return int(m.group(0)) if m else None
        return next((i for i, r in enumerate(stat["rungs"]) if r.lower() == str(x).lower()), None)

    here = at(value)
    for lv in stat.get("levels", []):
        low = at(lv["from"] or lv["name"])
        high = at(lv["to"]) if lv["to"] else low
        if here is not None and low is not None and high is not None and low <= here <= high:
            return lv["prompt"]
    return ""


def _level_lines(by_name: dict, rows: dict, key: str, values: dict, who: str) -> list[str]:
    names: dict[str, None] = {}
    for row in rows.values():
        if row[key]:
            names.update(dict.fromkeys(row[key]["source"][k] for k in ("stat", "tier", "talent")))
    return [f"- {who}, {n} {values[n]}: {words}" for n in names
            if n in by_name and n in values and (words := level_text(by_name[n], values[n]))]


def prompt_text(scenario: dict, state: dict, npcs: list[dict]) -> str:
    """The block for the GM notes: only during a fight in the Challenging style. Words only, no numbers to work out."""
    f = (state or {}).get("fight") or {}
    if not f.get("active") or not active(scenario, state):
        return ""
    stats = _stats(scenario)
    opponent = f.get("opponent") or "someone"
    kept = (state.get("fight_values") or {}).get(opponent)
    if kept is None:  # a fight the Aedo's tag started, before the player's first turn in it
        kept = _opponent_values(stats, dict(state), npcs, opponent)
    mine = player_values(stats, state, bool(f.get("tired")))
    theirs = fill_grades(stats, kept)
    rows = compare(stats, mine, theirs, bool(f.get("magic")))
    level = worst(rows)
    minimum = int(f.get("minimum", MINIMUM[level]))  # the one may_end enforces
    count = int(f.get("exchanges", 1))
    lines = ["## This fight (decided by the app: follow it, never quote it)",
             f"Opponent: {opponent}. Exchange {count}" + (f" of at least {minimum}." if minimum else ".")]
    for axis, row in rows.items():
        lines.append(f"{axis.capitalize()}: {'the player has the edge' if row['edge'] else AGAINST[row['level']]}.")
        sentence = area(stats)["sentences"].get(axis, {}).get(row["level"])
        if sentence:
            lines.append(sentence)
    lines.append(OVERALL[level])
    verdict = f.get("verdict") or {}
    if verdict.get("hit") == "blocked":
        lines.append("This turn: the player's attack is BLOCKED or dodged. It does not wound.")
    elif verdict.get("hit") == "lands":
        sev = verdict.get("severity", "hurts")
        how = f"LANDS, but {sev}" if sev == "barely hurts" else f"LANDS: {sev}"
        lines.append(f"This turn: the player's attack {how}" + (" (held back)." if verdict.get("light") else "."))
    blows = SEVERITY[_severity(rows["strength"]["theirs"], rows["durability"]["mine"])]
    lines.append(f"When the opponent's blows reach the player: {blows}.")
    if f.get("tired"):
        name = area(stats)["strain_name"] or "exhaustion"
        lines.append(f"The player is worn out ({name}): show it.")
    if f.get("released"):
        lines.append("The player stops fighting: let the fight end.")
    wait = "" if may_end(scenario, state) else f" (not before exchange {minimum} unless the player stops, flees or yields)"
    lines.append(f"When the fight is over{wait}, write [[fight end: won]] (won, lost or draw) on its own line.")
    by_name = {s["name"]: s for s in stats["stats"]}
    player = (state.get("player") or {}).get("name") or "The player"
    levels = _level_lines(by_name, rows, "mine", mine, player) + _level_lines(by_name, rows, "theirs", theirs, opponent)
    return "\n".join(lines + levels)


# ------------------------------------------------------------------ the side panel and the card editor
def guess(raw) -> dict | None:
    """What the app would use for a Combat area left empty: the card editor shows it for you to correct."""
    stats = cardstats.normalize(raw)
    if not stats:
        return None
    stats.pop("combat", None)
    return area(stats)


def _value_rows(stats: dict, kept: dict) -> list[dict]:
    """One row per stat the comparison reads: what the opponent has, and what their tier fills in."""
    used = {src[k] for sources in area(stats)["axes"].values() for src in sources for k in ("stat", "tier", "talent")}
    filled = fill_grades(stats, kept)
    return [{"name": s["name"], "value": kept.get(s["name"], ""),
             "from_tier": "" if s["name"] in kept else filled.get(s["name"], ""),
             "choices": s["rungs"] if s["kind"] == "ladder" else []}
            for s in stats["stats"] if s["name"] in used]


def view(scenario: dict, state: dict, npcs: list[dict]) -> dict:
    """The fight as the side panel shows it ({} for a card without stats). Changes nothing."""
    stats = _stats(scenario)
    if not stats:
        return {}
    chosen = style(scenario, state)
    out = {"style": chosen, "styles": list(cardstats.STYLES), "fight": None}
    f = (state or {}).get("fight") or {}
    if not f.get("active"):
        return out
    opponent = f.get("opponent") or "someone"
    shown = {"opponent": opponent, "measured": active(scenario, state),
             "opponents": [n["name"] for n in npcs if n.get("active", True)]}
    out["fight"] = shown
    if not shown["measured"]:
        return out
    kept = _opponent_values(stats, dict(state), npcs, opponent)  # a copy: looking remembers nothing
    rows = _rows(stats, state, kept, bool(f.get("magic")))
    level = worst(rows)
    shown.update(
        levels=[{"axis": a, "level": r["level"], "edge": r["edge"], "known": r["known"]} for a, r in rows.items()],
        difficulty=level, exchanges=int(f.get("exchanges", 1)), minimum=int(f.get("minimum", MINIMUM[level])),
        opening=int(f.get("opening", 0)), need=int(f.get("need", NEED[level])), strain=int(f.get("strain", 0)),
        strain_limit=STRAIN_LIMIT, tired=bool(f.get("tired")), strain_name=area(stats)["strain_name"],
        verdict=f.get("verdict") or {}, values=_value_rows(stats, kept))
    return out


def _remeasure(stats: dict, state: dict, npcs: list[dict]) -> None:
    """The opening needed and the fewest exchanges follow a change made in the panel."""
    f = state["fight"]
    theirs = _opponent_values(stats, state, npcs, f.get("opponent", ""))
    level = worst(_rows(stats, state, theirs, bool(f.get("magic"))))
    f.update(need=NEED[level], minimum=MINIMUM[level])


def edit(scenario: dict, state: dict, npcs: list[dict], change: dict) -> None:
    """One change from the side panel: style, opponent, the opponent's values or end. Nothing goes in the story."""
    stats = _stats(scenario)
    if not stats:
        raise ValueError("This card has no stats, so there are no combat styles.")
    action = change.get("action")
    if action == "style":
        if change.get("style") not in cardstats.STYLES:
            raise ValueError("Unknown combat style.")
        state["fight_style"] = change["style"]
        return
    f = state.get("fight") or {}
    if not f.get("active"):
        raise ValueError("No fight is going on.")
    if action == "end":
        state["fight"] = {"active": False}  # a wrong detection: no EXP, no line under the story
    elif action == "opponent":
        name = next((n["name"] for n in npcs if n["name"] == change.get("name")), None)
        if name is None:
            raise ValueError("That character is not in this game.")
        f.update(opponent=name, opening=0, verdict={})  # the strain is the player's: it stays
        _remeasure(stats, state, npcs)
    elif action == "values":
        opponent = f.get("opponent") or "someone"
        kept = dict(_opponent_values(stats, state, npcs, opponent))
        by_name = {s["name"]: s for s in stats["stats"]}
        for key, raw in (change.get("values") if isinstance(change.get("values"), dict) else {}).items():
            if key not in by_name:
                raise ValueError("That stat is not on this card.")
            if not str(raw or "").strip():
                kept.pop(key, None)
            elif value := _plain(by_name[key], raw):
                kept[key] = value
            else:
                raise ValueError("That value is not one of the stat's steps.")
        state["fight_values"] = {**(state.get("fight_values") or {}), opponent: kept}
        _remeasure(stats, state, npcs)
    else:
        raise ValueError("Unknown change to the fight.")
