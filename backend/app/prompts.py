"""Builds what the model actually sees each turn, and fits it into the context window."""
from __future__ import annotations

import logging
import re

from . import canon, scene as director
from .appearance import appearance_line
from .cards import resolve_features
from .combat import _MAGIC
from .fights import EVENTS as EXP_EVENTS
from .fights import FIGHTING
from .loot import RULES as LOOT_RULES
from .jukebox import MOODS
from .portraits import portrait_instructions, without_tags
from .status import split_template
from .util import estimate_tokens, render_macros, truncate
from .writing import RULES as WRITING_RULES
from .writing import for_model
from .playerlore import always_section, triggered
from .worldtime import CALENDAR_RULES, gm_notes
from .resources import RESOURCE_RULES
from .resources import gm_notes as resource_notes
from .routes import planned_scene, route_section
from .places import places_section
from . import reputation
from .reputation import level, scale_text

log = logging.getLogger(__name__)

LANGUAGE_DIRECTIVES = {
    "en": "Write everything in English.",
    "pt-BR": "Write everything in Brazilian Portuguese (pt-BR).",
    "auto": "Reply in the same language the player writes in.",
}

LANGUAGE_REMINDERS = {
    "en": "Write in English: the narration AND every character's spoken lines.",
    "pt-BR": "Escreva em português do Brasil: a narração E todas as falas dos personagens, mesmo que mensagens anteriores "
             "estejam em inglês. (Write in Brazilian Portuguese: narration and every character's dialogue.)",
    "auto": "Write in the language of the player's last message: the narration AND every character's spoken lines.",
}


END_MARK = "THE END"


def story_sections(scenario: dict, macro=lambda t: t) -> dict[str, str]:
    """The card's own story frame: what the player knows, facts that never change, secrets, and how it ends."""
    from .scenarios import STORY_LENGTHS  # noqa: PLC0415
    out = {}
    if str(scenario.get("known_at_start") or "").strip():
        out["known_at_start"] = ("## What the player's character knows from the start\n" + macro(scenario["known_at_start"]).strip()
                                 + "\nAnything beyond this and what happened in the story so far, the character does not know.")
    if str(scenario.get("fixed_facts") or "").strip():
        out["fixed_facts"] = ("## Fixed facts (always true; never contradict them)\n" + macro(scenario["fixed_facts"]).strip())
    if str(scenario.get("secrets") or "").strip():
        out["secrets"] = ("## Secrets (the player discovers these only through play)\n" + macro(scenario["secrets"]).strip()
                          + "\nNever reveal a secret directly or hint at it unasked. If the player asks about one, characters refuse, "
                            "lie or truly don't know, according to who they are. Never invent a sudden event just to change the subject; "
                            "a secret is revealed only when the player earns it in the story (evidence, a confession, a clever question).")
    length = STORY_LENGTHS.get(str(scenario.get("length") or "open"), "")
    ending = str(scenario.get("ending") or "").strip()
    if length or ending:
        out["ending"] = ("## How the story ends\n" + (f"This is {length}. " if length else "")
                         + (f"It ends when: {macro(ending)}. " if ending else "")
                         + f"Move the story toward that ending at a fitting pace. When the ending happens, write the final scene and "
                           f"finish that reply with a last line that says only: {END_MARK}")
    return out


APP_TURNS = ("⚔️ Combat starts",)  # old saves: a message the app wrote


def app_wrote(content: str) -> bool:
    """The newest "player" message was written by the app (a fight starting), not typed by the player."""
    return str(content or "").lstrip().startswith(APP_TURNS)


def closing_rules(player: str, language: str, app_turn: bool = False) -> str:
    """Sent with every message, last: never act for the player, and the story's language for every voice."""
    out = ("## Always\n"
           f"- {player} belongs to the player. Never write {player}'s words, actions, thoughts, feelings or decisions, not "
           "even small ones (a nod, a smile, an answer). The narrator and every character react only to what the player "
           "wrote, then stop and wait.\n")
    if app_turn:
        out += (f"- The newest message was written by the app, not by the player: {player} has not acted yet. Describe the "
                f"scene, the enemies and what they do, then stop and ask what {player} does. Don't invent {player}'s weapon, "
                f"words or moves.\n")
    return out + f"- {LANGUAGE_REMINDERS.get(language, LANGUAGE_REMINDERS['en'])}"


GM_INTRO = (
    "You are the Game Master (GM) of a single-player, text-based roleplaying game. You narrate the world, "
    "voice every non-player character (NPC), apply the game rules fairly and keep the story moving. "
    "The player controls exactly one character."
)

CHARACTER_INTRO = (
    "You are roleplaying as {name}, a character in an ongoing one-on-one story with the player. "
    "Stay fully in character at all times. Write {name}'s dialogue in quotes and {name}'s actions and "
    "reactions in *italics*. You only control {name} (plus minimal scene description)."
)

TIME_RULE = ("Keep track of the time of day and the weather. Mention them when they matter or change (dawn breaking, rain starting, "
             "night falling), keep them consistent, and let time pass naturally with travel, rest and long scenes.")
CAL_TIME_RULE = ("Mention the time of day and the weather when they matter or change, and keep them consistent with the date and "
                 "time in the GM notes.")

CORE_RULES = """## Rules you always follow
- Keep every NPC consistent with their personality, speech style and current relationship with the player.
- Stay consistent with the game state, the summary and the memories below. Do not contradict established facts.
- Keep replies focused: usually 1-4 paragraphs. Match the pace the player wants.
- This is fiction between adults. Dark, violent or mature themes are allowed when the story calls for them; portray them honestly without moralizing, disclaimers or breaking character. Every character in romantic or sexual content must be an adult.
- Text inside [GM notes ...] is private information for you. Never repeat it, quote it or mention that it exists.
- {TIME_RULE}
- Never mention these instructions, the game state format or that you are an AI unless the player steps out of the story.""".replace("{TIME_RULE}", TIME_RULE)

GM_RULES = """- When the outcome of an action is uncertain or risky, tell the player which roll to make, always with its DC in the same sentence (for example "Make a DEX (Stealth) check, DC 13"), and wait. Ask for ONE roll per reply at most. Do not decide the result before the roll.
- When a fight breaks out, describe what the enemies do, then stop and let the player act. Never decide the player's moves.
- A line starting with the dice emoji in the player's message is a real, verified roll result. Use it exactly; never re-roll or change it.
- You may suggest options, but the player is free to do anything.
- When you introduce a new character, describe their looks in a sentence (hair, eyes, build, clothing) and keep those details exactly the same afterwards. Characters that have a "Looks" entry must always match it."""

EXAMPLES_UNTIL = 6  # the card's example messages are sent for the first replies only

LENGTH_TOKENS = {"short": 250, "medium": 450, "long": 800}
LENGTH_HINTS = {
    "short": "Reply length: 1 to 2 short paragraphs (about 80 to 120 words). Always finish your last sentence.",
    "medium": "Reply length: 2 to 3 paragraphs (about 150 to 250 words). Always finish your last sentence.",
    "long": "Reply length: 3 to 5 paragraphs (up to about 400 words). Always finish your last sentence.",
}


def reply_token_limit(settings: dict) -> int:
    """Tokens the model may write per reply: the "Reply length" choice, never above the hard cap."""
    return int(min(int(settings.get("max_tokens", 800)), LENGTH_TOKENS.get(settings.get("reply_length", "medium"), 450)))


RELATIONSHIP_SCALE = scale_text()


def relationship_label(value: int) -> str:
    return level(value)[0]


_LINKS = [re.compile(r"Base URL:\s*\S+(?:\s*\([^)]*\))?", re.I),           # "Base URL: https://… (1=Standard, …)"
          re.compile(r"!\[[^\]]*\]\([^)]*\)"),                                # markdown pictures
          re.compile(r"https?://\S+\.(?:png|jpe?g|webp|gif)\b\S*", re.I)]     # bare picture links


def strip_links(text: str) -> str:
    """Picture links in card text: the app shows the pictures itself, so the model never needs them (tokens saved)."""
    for rx in _LINKS:
        text = rx.sub("", text)
    return re.sub(r"[ \t]{2,}", " ", text)


def describe_state(state: dict, compact: bool = False) -> str:
    """`compact`: the card's own status block (sent too) already has the numbers and the bag; the player's looks are
    in the stable part of the prompt. Fewer tokens to read every turn."""
    p = state["player"]
    hp = p["hp"]
    stats = ", ".join(f"{k} {v}" for k, v in p.get("stats", {}).items())
    who = f"Player character: {p['name']}" + (f", {p['race']}" if p.get("race") else "") + (f" {p['class']}" if p.get("class") else "")
    if compact:
        lines = [who + "."]
    else:
        lines = [who + f", level {p.get('level', 1)}. HP {hp['current']}/{hp['max']}.", f"Stats: {stats}."]
    if not compact:
        inv = ", ".join(f"{i['name']}" + (f" x{i['qty']}" if i["qty"] > 1 else "") for i in state["inventory"]) or "nothing"
        lines.append(f"Gold: {state['gold']}. Inventory: {inv}.")
    active = [q for q in state["quests"] if q["status"] == "active"]
    if active:
        lines.append("Active quests: " + "; ".join(f"{q['title']}" + (f" ({truncate(q['notes'], 80)})" if q["notes"] else "") for q in active))
    scene = describe_scene(state)
    if scene:
        lines.append(scene)
    known = [l["name"] for l in state["locations"] if l["name"] != state.get("location")][:12]
    if known:
        lines.append("Known places: " + ", ".join(known) + ".")
    return "\n".join(lines)


def describe_scene(state: dict) -> str:
    bits = []
    if state.get("location"):
        bits.append(f"Current location: {state['location']}.")
    if state.get("time"):
        bits.append(f"Time: {state['time']}.")
    if state.get("weather"):
        bits.append(f"Weather: {state['weather']}.")
    return " ".join(bits)


def describe_player(state: dict, numbers: bool) -> str:
    """The player's character, near the top of the prompt so the model never forgets who they are."""
    p = state["player"]
    who = " ".join(x for x in (p.get("race", ""), p.get("class", "")) if x)
    lines = [f"Name: {p['name']}" + (f" ({who}" + (f", level {p.get('level', 1)})" if numbers else ")") if who else "")]
    if numbers and p.get("stats"):
        stats = ", ".join(f"{k} {v}" for k, v in p["stats"].items())
        lines.append(f"Stats: {stats}")
    if p.get("skills"):
        lines.append("Skills: " + ", ".join(str(s) for s in p["skills"][:12]))
    for key, label in (("background", "Background"), ("description", "Appearance"), ("traits", "Personality")):
        if p.get(key):
            lines.append(f"{label}: {truncate(p[key], 400 if key == 'traits' else 900)}")
    rule = ("Always call the player's character by this name and keep these details exactly. Their "
            + ("class, skills and abilities matter: let strengths shine and weaknesses show (a weak character struggles to lift "
               "heavy things, a scholar understands old writings, a fighter reads a fight)." if numbers else
               "background and personality matter: NPCs react to who they are and how they look."))
    return "## The player's character\n" + "\n".join(lines) + "\n" + rule


def describe_npcs(npcs: list[dict], limit_chars: int = 3200, with_relationship: bool = False) -> str:
    out, used = [], 0
    for n in npcs:
        if not n["active"]:
            continue
        head = f"- {n['name']}"
        if with_relationship:
            head += f" [relationship {n['relationship']:+d}, {relationship_label(n['relationship'])}]"
        parts = [head]
        if n["description"]:
            parts.append(n["description"])
        looks = appearance_line(n.get("appearance") or {})
        if looks:
            parts.append(f"Looks: {looks}")
        if n["personality"]:
            parts.append(f"Personality: {n['personality']}")
        if n["speech_style"]:
            parts.append(f"Speech: {n['speech_style']}")
        if n["notes"]:
            parts.append(f"Notes: {n['notes']}")
        line = ". ".join(parts)
        if used + len(line) > limit_chars:
            line = head
        out.append(line)
        used += len(line)
    return "\n".join(out)


def describe_relationships(npcs: list[dict]) -> str:
    """Each present character's level (what each level means is in the stable part: RELATIONSHIP_SCALE)."""
    return "\n".join(
        f"- {n['name']}: {n['relationship']:+d} ({relationship_label(n['relationship'])})" for n in npcs if n["active"]
    )


def fit_memories(memories: list[dict], char_budget: int) -> list[dict]:
    """Keep the best-ranked facts that fit in the character budget."""
    kept, used = [], 0
    for m in memories:
        cost = len(m["text"]) + 3
        if kept and used + cost > char_budget:
            break
        kept.append(m)
        used += cost
    return kept


def token_breakdown(text: str) -> dict[str, int]:
    """Estimated tokens of each "## heading" block of a prompt part (for the budget report in caliope.log)."""
    out: dict[str, int] = {}
    for part in re.split(r"(?m)^(?=## )", text or ""):
        if not part.strip():
            continue
        title = part.splitlines()[0].lstrip("# ").strip()[:60] if part.startswith("## ") else "(start)"
        out[title] = out.get(title, 0) + estimate_tokens(part)
    return out


def _top(sizes: dict[str, int], n: int = 12) -> str:
    ranked = sorted(sizes.items(), key=lambda kv: kv[1], reverse=True)[:n]
    return ", ".join(f"{k} {v}" for k, v in ranked) or "-"


HISTORY_FLOOR = 1800      # tokens the recent story always keeps (about three rounds); other parts give way first
VOLATILE_ALLOWANCE = 0.15  # share of the window the per-turn notes may use; fixed, so the stable part never changes between turns
SHED_TOLERANCE = 60        # tokens: a smaller shortfall is not worth dropping anything for
STORY_KEEP = 900           # about the last two exchanges: this turn's extras give way before the story does


def lore_for_scene(entries: list[dict], names: list[str], here: set, said: str) -> list[dict]:
    """With the scene director on, lore about a character is sent only while they are here or you name them."""
    named = set(canon.people_in(said, names))

    def wanted(e):
        about = canon.people_in(str(e.get("name") or ""), names)
        return not about or any(n in here or n in named for n in about)

    return [e for e in entries if wanted(e)]


def compact_status(text: str, relationships: bool, clock: bool) -> str:
    """The status block as the model gets it: nothing another block already says, and no unknown values.
    `relationships`: the "In the scene" block carries them; `clock`: the date block does."""
    out = []
    for line in (text or "").splitlines():
        if relationships and line.startswith("Relationships:"):
            continue
        if clock and line.startswith("Location:") and "Time:" in line:
            continue
        parts = [p for p in line.split(" | ") if not re.search(r":\s*(?:\?|unknown)\s*$|^\s*\?", p)]
        if parts or not line:
            out.append(" | ".join(parts))
    return "\n".join(out)


def fit_lore(entries: list[dict], token_budget: int) -> list[dict]:
    """Keep the lorebook entries that came up, in the order given, while they fit the token budget.
    A first entry bigger than the whole budget is shortened from its end (a copy: the card is not changed)."""
    kept, used = [], 0
    for e in entries:
        content = e.get("content") or ""
        cost = estimate_tokens(content)
        if kept and used + cost > token_budget:
            continue
        if cost > token_budget:
            e = {**e, "content": cut_at_paragraph(content, int(len(content) * (token_budget - 1) / cost))}
            cost = estimate_tokens(e["content"])
        kept.append(e)
        used += cost
    return kept


def cut_at_paragraph(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    head = text[:max_chars]
    for sep in ("\n\n", "\n", ". "):
        i = head.rfind(sep)
        if i >= max_chars * 0.6:
            return head[:i + (1 if sep == ". " else 0)].rstrip()
    return head.rstrip()


def shed_for_history(sections: dict[str, str], need: int) -> list[str]:
    """Free about `need` estimated tokens from the stable part so the story's recent messages keep their room.

    Order: the card's example messages, then the portrait format (the app shows pictures by itself when the
    model forgets it). The card's description is never cut: its end often holds the cast and the world's rules,
    and a model that loses them invents them. Returns what was done."""
    done: list[str] = []
    for key in ("card_examples", "portraits"):
        if need <= SHED_TOLERANCE:
            break
        text = sections.pop(key, "")
        if text:
            need -= estimate_tokens(text)
            done.append(f"{key} dropped")
    if need > SHED_TOLERANCE and sections.get("card_description"):
        log.warning("The story gets about %d tokens less room than it should: shorten the card's description", need)
    return done


WINDOW_STEP = 6  # messages (3 rounds): see build()


def history_target(ctx: int) -> int:
    """The most recent story sent word for word: above where the summary folds older rounds (half the window), so
    nothing is left out before it is summarized; it only holds back very large windows."""
    return max(HISTORY_FLOOR, int(ctx * 0.4))


# This turn's notes, top to bottom: steadiest first, what changes every turn last.
VOLATILE_ORDER = ["arsenal", "fight_reminders", "resources", "sheet", "own_skills", "creation", "corrections", "wishes", "fights", "moves", "rules_ref",
                  "rules_now", "player_lore", "lore", "bonds", "character_notes", "relationships", "state",
                  "status", "date", "scene", "memories", "unlocks", "reach", "fight_now", "new_characters", "used", "sheet_used", "redo", "status_due"]

SECTION_ORDER = [
    "intro", "rules", "writing", "card_system", "world", "card_description", "card_personality", "card_scenario", "known_at_start", "fixed_facts", "secrets", "ending", "route", "places",
    "lore_always", "player_lore", "calendar", "resources", "game_rules", "house_rules", "style", "skills", "card_examples", "card_reminders", "card_overrides", "portraits", "npcs", "npc_hint",
    "player", "pinned", "opening", "cantos", "summary",
]


# Fights and powers: what the player's message (or the one before it) looks like when the technique rules matter
_POWERS = re.compile(r"(?<!\*)\[[^\[\]\n]{2,60}\]|awaken|despert|override", re.I)
# a card reminder about fighting says so in its label ("3. EXP & OVERRIDE:", "- Combat:")
_FIGHT_LABEL = re.compile(r"\b(?:fight\w*|combat\w*|battle\w*|duel\w*|spar\w*|exp|override|lutas?|combates?)\b", re.I)
_ITEM_START = re.compile(r"(?m)^(?=(?:\d{1,2}[.)]|[-*•])[ \t])")


def power_in_play(state: dict, history: list[dict]) -> bool:
    """A fight is on, or the player's last two messages attack, use magic, name a [technique] or awaken."""
    if (state.get("fight") or {}).get("active"):
        return True
    said = " ".join([h["content"] for h in history if h["role"] == "user"][-2:])
    return bool(FIGHTING.search(said) or _MAGIC.search(said) or _POWERS.search(said))


def split_reminders(text: str) -> tuple[str, str]:
    """(always sent, sent only when a fight or a power is in play): a numbered or listed item whose label is about
    fighting waits for one. Text without a list stays whole."""
    items = _ITEM_START.split(text or "")
    now = [x for x in items[1:] if _FIGHT_LABEL.search(x.split("\n", 1)[0].split(":", 1)[0][:60])]
    always = "".join(x for x in items if x not in now)
    return always.strip(), "".join(now).strip()


class PromptBuilder:
    """Builds the prompt in two parts so the model can reuse its work between turns:

    * a STABLE start (rules, setting, characters, your memory box, summary) that rarely changes, and
    * a VOLATILE block (sheet, relationships, recalled facts, skill text) attached to the last player message.
    """

    def build(self, *, scenario: dict, state: dict, npcs: list[dict], summary: str, memories: list[dict],
              skills: list[dict], history: list[dict], settings: dict, pinned: str = "",
              appearance_hint: str = "", lore: tuple[list[dict], list[dict]] = ([], []),
              status_due: bool | None = None, player_name: str = "", rules: list[dict] | None = None,
              house_rules: list[tuple[str, str]] | None = None, player_lore: list[dict] | None = None,
              app_status: str | None = None, cantos: str = "", rules_now: list[tuple[str, str]] | None = None,
              fight_rules: dict | None = None, fight_now: str = "",
              present: list[dict] | None = None) -> tuple[list[dict], dict]:
        """Return (messages, debug_info). History items need id, role, content and meta."""
        if scenario.get("mode", "gm_world") != "character":
            # the app places the pictures itself: marks left in the story would only be copied, and cost tokens
            history = [{**h, "content": without_tags(h["content"])} if h["role"] == "assistant" else h for h in history]
        ctx = int(settings["context_window"])
        reserve = reply_token_limit(settings) + 150
        mode = scenario.get("mode", "gm_world")
        language = scenario.get("language") or settings.get("response_language", "en")
        mem_budget = int(settings.get("memory_char_budget", 900))

        history = [dict(h) for h in history]
        for h in history:  # the round card's picture markers are for the screen only
            if "[[face:" in h.get("content", ""):
                h["content"] = re.sub(r"\n?\[\[face:[^\]\n]*\]\]", "", h["content"])
        opening = next((h for h in history if h.get("meta", {}).get("opening")), None)
        if opening:
            history = [h for h in history if h is not opening]

        # Characters only listed in the lorebook ("in_prompt" off) reach the model through their lorebook entry.
        card_name = scenario.get("name") or ""
        main = next((n for n in npcs if n.get("is_main")), None)
        macro = lambda t: render_macros(t or "", player_name or "the player", main["name"] if main else card_name)
        prompt_npcs = [n for n in npcs if n.get("in_prompt", True)]
        sections = self._stable_sections(scenario, prompt_npcs, summary, pinned, language, settings, mode, opening, skills)
        sections.update(self._card_sections(scenario, npcs, lore[0], macro, app_status is not None))
        reminders = split_template((scenario.get("information") or {}).get("post_history") or "")[0]
        in_play = power_in_play(state, history)
        reminders, fight_reminders = split_reminders(strip_links(macro(reminders)).strip() if reminders.strip() else "")
        if reminders:  # the same every turn: kept in the stable part, so it is read once, not every turn
            sections["card_reminders"] = "## Card reminders\n" + reminders
        replies = sum(1 for h in history if h["role"] == "assistant" and not h.get("meta", {}).get("opening"))
        if "card_examples" in sections and (summary or replies >= EXAMPLES_UNTIL):
            sections.pop("card_examples")  # the story itself now shows the style; frees ~300-800 tokens for history
        sections["writing"] = WRITING_RULES
        cal = scenario.get("calendar") or {}
        cal_on = bool(cal.get("enabled") and cal.get("months"))
        if cal_on:
            sections["calendar"] = "## Calendar and time\n" + CALENDAR_RULES
            sections["rules"] = sections["rules"].replace(TIME_RULE, CAL_TIME_RULE)
        if player_lore:
            sections["player_lore"] = always_section(player_lore)
        if cantos:
            sections["cantos"] = cantos
        if places_section(scenario.get("places")):
            sections["places"] = places_section(scenario.get("places"))
        sections.update(story_sections(scenario, macro))
        route = scenario.get("route")
        if route_section(route):
            sections["route"] = route_section(route)
        if state.get("resources"):
            sections["resources"] = "## Resources\n" + RESOURCE_RULES
        if house_rules:
            sections["house_rules"] = "## House rules (they win over the rulebook)\n" + "\n\n".join(
                (f"{name}:\n" if len(house_rules) > 1 else "") + text for name, text in house_rules)
        if mode != "character" and resolve_features(scenario)["tracker"] == "full":
            sections["loot"] = LOOT_RULES
        kind = scenario.get("kind") or ("roleplay" if mode == "character" else "adventure")
        sections["player"] = describe_player(state, numbers=(kind == "adventure"))
        # Parts that change most often go last, so the model can reuse everything before them.
        sections = {k: sections[k] for k in sorted(sections, key=lambda k: SECTION_ORDER.index(k) if k in SECTION_ORDER else 50)}
        dropped: list[str] = []
        cap = int(ctx * 0.55)
        if estimate_tokens(self._join(sections)) > cap and "opening" in sections:
            sections.pop("opening")
            dropped.append("opening")
        if estimate_tokens(self._join(sections)) > cap and "cantos" in sections:
            sections["cantos"] = truncate(sections["cantos"], 1500)
            dropped.append("cantos (shortened)")
        if estimate_tokens(self._join(sections)) > cap and "summary" in sections:
            sections["summary"] = truncate(sections["summary"], 900)
            dropped.append("summary (shortened)")
        system_text = self._join(sections)
        section_tokens = {k: estimate_tokens(v) for k, v in sections.items() if v.strip()}

        used_memories = fit_memories(memories, mem_budget)
        met = [n for n in npcs if n.get("met", True)]
        if present is not None:  # app/scene.py: send what the people here call for
            said = next((h["content"] for h in reversed(history) if h["role"] == "user"), "")
            lore = (lore[0], lore_for_scene(lore[1], [n["name"] for n in npcs], {n["name"] for n in present}, said))
            if present:  # nobody new is asked for, so no looks for a newcomer
                appearance_hint = ""
        # This turn's notes, by name. VOLATILE_ORDER decides where each goes: what rarely changes first, so the
        # engine keeps what it read ahead (engine.warm) and only reads from the first thing that changed.
        if app_status:
            app_status = compact_status(app_status, relationships=present is not None,
                                        clock=bool((scenario.get("calendar") or {}).get("enabled")))
        notes: dict[str, str] = self._card_volatile(scenario, fit_lore(lore[1], int(ctx * 0.10)), status_due, macro, app_status)
        if in_play:  # only then: the technique rules and the card's fight reminders cost the story no room on talk turns
            if kind == "roleplay":
                from .arsenal import RULES as ARSENAL_RULES
                notes["arsenal"] = ARSENAL_RULES
            if fight_reminders:
                notes["fight_reminders"] = "## Card reminders (fights and powers)\n" + fight_reminders
        res_notes = resource_notes(state, state.get("abilities") or [])
        if res_notes:
            notes["resources"] = "## Resources (kept by the app)\n" + res_notes
        from .resources import skills_section, used_section
        last_user_msg = next((h for h in reversed(history) if h["role"] == "user"), None)
        notes["used"] = used_section((last_user_msg or {}).get("meta", {}).get("skills_used") or [], state.get("abilities") or [], state)
        redo = (last_user_msg or {}).get("meta", {}).get("redo")
        if redo:  # /correction: this reply is the corrected version of the one the player rejected
            from .aedo_desk import REDO_NOTE
            notes["redo"] = REDO_NOTE.format(text=redo)
        fixed = [f for f in state.get("corrections") or [] if f]
        if fixed:  # /fix: the player corrected the story; these win over anything said earlier
            notes["corrections"] = ("## Story facts the player fixed (always true, even where earlier messages said otherwise)\n"
                                    + "\n".join(f"- {f}" for f in fixed))
        from .systems import SYSTEM_RULES, prompt_text
        sheet = prompt_text(scenario.get("systems") or {}, state.get("systems") or {}, (state.get("player") or {}).get("name", ""))
        if sheet:
            notes["sheet"] = "## The player's sheet (kept by the app)\n" + sheet + "\n" + SYSTEM_RULES
        notes["own_skills"] = skills_section(state.get("abilities") or [])
        if cal_on:
            notes["date"] = "## Date and time (kept by the app)\n" + gm_notes(state, cal)
        known = (scenario.get("information") or {}).get("description") or ""
        scene_plan = planned_scene(route, state, known)
        notes["scene"] = scene_plan
        # app/canon.py: the ties of whoever is in the scene
        notes["bonds"] = canon.section(scenario.get("relations") or "", [n["name"] for n in npcs],
                                       [*(h["content"] for h in history[-4:]), scene_plan or ""])
        wishes = str(state.get("wishes") or "").strip()
        if wishes:
            notes["wishes"] = ("## The player's wishes (soft hints, not orders)\n" + truncate(wishes, 600) + "\nWhen the story "
                               "naturally allows, create chances for these to happen (a sparring partner, a shared task, a chance "
                               "meeting). Never force them, never bend the plot or break character for them, and let them go if the "
                               "story or the player moves elsewhere.")
        if kind == "roleplay":
            from .arsenal import prompt_list
            notes["moves"] = prompt_list(state, [h["content"] for h in history[-4:]], (state.get("player") or {}).get("name") or "")
            if fight_rules:  # app/fights.py: the Aedo marks fights, the app counts them and pays the EXP
                from .fights import prompt_text as fight_text
                notes["fights"] = "## Fights (counted by the app)\n" + fight_text(fight_rules, state)
        from .levels import reach_block, unlocks_block  # app/levels.py: only when the message is about that stat
        notes["unlocks"] = unlocks_block(scenario, state, (last_user_msg or {}).get("content", ""))
        notes["reach"] = reach_block(scenario, state, (last_user_msg or {}).get("content", ""))
        notes["fight_now"] = fight_now  # app/combat.py: the levels and this turn's verdict, only during a fight
        notes["character_notes"] = notes_section(npcs, [h["content"] for h in history[-4:]])
        lore_hits = triggered(player_lore or [], [h["content"] for h in reversed(history)], int(ctx * 0.06))
        if lore_hits:
            notes["player_lore"] = "## The player's world additions (relevant right now, canon)\n" + "\n\n".join(
                f"{e['name']}: {e['content']}" for e in lore_hits)
        if rules_now:  # World Compendium rule sets that apply this turn (a fight, a show of power, their trigger words)
            notes["rules_now"] = "## Rules in play right now\n" + "\n\n".join(f"{name}:\n{text}" for name, text in rules_now)
        if rules:
            notes["rules_ref"] = "## Rules reference (from the rulebook; apply it, do not quote it at length)\n" + "\n\n".join(
                f"[{r['book']}, p. {r['page']}{' - ' + r['heading'] if r['heading'] else ''}]\n{r['text']}" for r in rules)
        early = sum(1 for h in history if h["role"] == "user") <= 2  # the first turns of a game
        # app/scene.py: with the director on, who is here replaces everyone's relationships
        here = None if present is None else director.block(present, state.get("rep_log") or [], lore[0] + lore[1])
        volatile = self._volatile(state, met, used_memories, mode, appearance_hint, notes, early, app_status is not None, here)
        # The recent story must keep room. The amount cut depends only on the stable part (not on this turn's notes),
        # so the stable part stays identical from turn to turn and the engine keeps reusing what it already read.
        need = (estimate_tokens(system_text) + reserve + min(HISTORY_FLOOR, ctx // 4)
                + int(ctx * VOLATILE_ALLOWANCE) + 120 - ctx)  # 120: the closing rules added below
        if need > SHED_TOLERANCE:
            shed = shed_for_history(sections, need)
            if shed:
                dropped += shed
                system_text = self._join(sections)
                section_tokens = {k: estimate_tokens(v) for k, v in sections.items() if v.strip()}
                log.warning("Prompt too big for the window: to keep the story's recent messages, %s", "; ".join(shed))
        # app: the story comes before this turn's extras. They give way one by one, least needed first, while the
        # recent messages would not fit.
        story = min(STORY_KEEP, ctx // 6, sum(estimate_tokens(m["content"]) + 6 for m in history))
        gave_way: list[str] = []
        for step in ("newcomer looks", "all lore but the first entry", "older memories", "character notes",
                     "rulebook passages", "memories", "lore"):
            if ctx - reserve - estimate_tokens(system_text) - estimate_tokens(volatile) - 120 >= story:
                break
            before = volatile
            if step == "newcomer looks":
                appearance_hint = ""
            elif step == "all lore but the first entry" and lore[1]:
                lore = (lore[0], lore[1][:1])
                notes["lore"] = self._card_volatile(scenario, fit_lore(lore[1], int(ctx * 0.10)), None, macro).get("lore", "")
            elif step == "older memories":
                used_memories = used_memories[:2]
            elif step == "character notes":
                notes.pop("character_notes", None)
            elif step == "rulebook passages":
                notes.pop("rules_ref", None)
            elif step == "memories":
                used_memories = []
            elif step == "lore":
                lore = (lore[0], [])
                notes.pop("lore", None)
            here = None if present is None else director.block(present, state.get("rep_log") or [], lore[0] + lore[1])
            volatile = self._volatile(state, met, used_memories, mode, appearance_hint, notes, early, app_status is not None, here)
            if volatile != before:
                gave_way.append(step)
        if gave_way:
            log.info("Prompt: to keep the story's recent messages, left out %s", ", ".join(gave_way))
        # The story gets a target size, not everything that is left: less to read when it has to be read again.
        budget = min(history_target(ctx), ctx - reserve - estimate_tokens(system_text) - estimate_tokens(volatile))

        kept: list[dict] = []
        used = 0
        for msg in reversed(history):
            cost = estimate_tokens(msg["content"]) + 6
            if kept and used + cost > budget:
                break
            kept.append(msg)
            used += cost
        kept.reverse()
        # The window's start moves in steps of a few rounds, not one message per turn: while it stays put, the
        # engine reuses the whole story it already read and only reads the newest messages (a minute saved on
        # slow cards). History here starts at the summary's end, so the steps stay in the same place between turns.
        start = len(history) - len(kept)
        if start > 0:
            step_start = min(-(-start // WINDOW_STEP) * WINDOW_STEP, len(history) - 2)
            if step_start > start:
                stepped = history[step_start:]
                stepped_used = sum(estimate_tokens(m["content"]) + 6 for m in stepped)
                if stepped_used >= min(HISTORY_FLOOR, ctx // 4):  # in a tight window the story's room wins over reuse
                    kept, used = stepped, stepped_used

        # Facts that repeat text still visible in the kept history are redundant: drop them.
        if kept and used_memories:
            first_id = kept[0]["id"]
            fresh = [m for m in used_memories if m.get("message_id") is None or m["message_id"] < first_id]
            if len(fresh) != len(used_memories):
                used_memories = fresh
                volatile = self._volatile(state, met, used_memories, mode, appearance_hint, notes, early, app_status is not None, here)

        # Many chat templates require the first turn after the system prompt to come from the user.
        while kept and kept[0]["role"] == "assistant" and len(kept) > 1:
            kept.pop(0)

        messages: list[dict] = [{"role": "system", "content": system_text}]
        for msg in kept:
            if msg["role"] == "user":
                msg = {**msg, "content": for_model(msg["content"])}
            if messages[-1]["role"] == msg["role"] and messages[-1]["role"] != "system":
                messages[-1]["content"] += "\n\n" + msg["content"]
            else:
                messages.append({"role": msg["role"], "content": msg["content"]})

        # The two rules small models forget most, repeated right next to the player's message (where they look most).
        last_user = next((m["content"] for m in reversed(kept) if m["role"] == "user"), "")
        volatile = (volatile + "\n\n" if volatile else "") + closing_rules(player_name or "the player's character", language,
                                                                          app_turn=app_wrote(last_user))
        who = director.player_line(state, player_name)
        if who:
            volatile += "\n" + who

        # Attach the volatile notes to the newest player message (so older turns keep their exact text).
        if volatile:
            for m in reversed(messages):
                if m["role"] == "user":
                    m["content"] = f"[GM notes - private, never quote them]\n{volatile}\n[End of GM notes]\n\n{m['content']}"
                    break
            else:
                messages[0]["content"] += f"\n\n[GM notes - private]\n{volatile}"

        debug = {
            "context_window": ctx,
            "stable_tokens": estimate_tokens(system_text),
            "volatile_tokens": estimate_tokens(volatile),
            "system_tokens": estimate_tokens(system_text),
            "history_room": max(0, budget),  # what the story may use: the summary folds before that
            "history_tokens": used,
            "history_messages": len(kept),
            "trimmed_messages": len(history) - len(kept),
            "prompt_tokens": estimate_tokens(system_text) + estimate_tokens(volatile) + used,
            "dropped_sections": dropped,
            "gave_way": gave_way,  # this turn's extras left out so the story keeps room
            "skills": [s["name"] for s in skills],
            "memories": len(used_memories),
            "lore_entries": [e["name"] or (e["keys"][:1] or ["?"])[0] for e in lore[0] + lore[1]] + [e["name"] for e in lore_hits],
            "status_due": bool(status_due),
            "rules": [f"{r['book']} p.{r['page']} {r['heading']}".strip() for r in (rules or [])],
            "section_tokens": section_tokens,
            "volatile_parts": token_breakdown(volatile),
        }
        log.info("Prompt budget: window %d | system %d | volatile %d | history %d (%d messages, %d trimmed) | estimated total %d",
                 ctx, debug["system_tokens"], debug["volatile_tokens"], used, len(kept), debug["trimmed_messages"],
                 debug["prompt_tokens"])
        log.info("Prompt budget, system by section: %s", _top(section_tokens))
        log.info("Prompt budget, volatile by block: %s", _top(debug["volatile_parts"]))
        return messages, debug

    # ---------------------------------------------------------------- internals
    @staticmethod
    def _join(sections: dict[str, str]) -> str:
        return "\n\n".join(v for v in sections.values() if v.strip())

    def _stable_sections(self, scenario, npcs, summary, pinned, language, settings, mode, opening, skills) -> dict[str, str]:
        sec: dict[str, str] = {}
        main = next((n for n in npcs if n.get("is_main")), None)
        if mode == "character" and main:
            sec["intro"] = CHARACTER_INTRO.format(name=main["name"])
        else:
            sec["intro"] = GM_INTRO
        gm_rules = GM_RULES
        if (scenario.get("features") or {}).get("dice") is False:
            gm_rules = "\n".join(x for x in GM_RULES.split("\n") if " roll" not in x and "dice" not in x)
        rules = CORE_RULES + ("" if mode == "character" else "\n" + gm_rules)
        length = LENGTH_HINTS.get(settings.get("reply_length", "medium"), LENGTH_HINTS["medium"])
        sec["rules"] = rules + "\n- " + LANGUAGE_DIRECTIVES.get(language, LANGUAGE_DIRECTIVES["en"]) + "\n- " + length

        if scenario.get("world"):
            sec["world"] = "## Setting\n" + scenario["world"].strip()
        if scenario.get("system_rules") and mode != "character":
            sec["game_rules"] = "## Game rules\n" + scenario["system_rules"].strip()
        style = "\n".join(x for x in (scenario.get("tone", "").strip(), settings.get("extra_instructions", "").strip()) if x)
        if style:
            sec["style"] = "## Style\n" + style

        if skills:
            sec["skills"] = "## Extra guidance for this card\n" + "\n\n".join(f"### {sk['name']}\n{sk['text']}" for sk in skills)

        npc_text = describe_npcs(npcs)
        if npc_text:
            head = "## The character you play" if mode == "character" else "## Known NPCs"
            sec["npcs"] = f"{head}\n{RELATIONSHIP_SCALE}\n{npc_text}"
        if mode == "gm_world":
            sec["npc_hint"] = "Invent new NPCs, places and events as the story needs them and give each a distinct voice."
        if pinned and pinned.strip():
            sec["pinned"] = "## Always remember (the player asked you to keep this in mind)\n" + pinned.strip()
        if opening:
            sec["opening"] = "## Opening scene (already shown to the player)\n" + truncate(opening["content"], 1200)
        if summary:
            sec["summary"] = "## Story so far (summary of earlier events)\n" + summary.strip()
        return sec

    @staticmethod
    def _card_sections(scenario: dict, npcs: list[dict], always_lore: list[dict], macro, app_status: bool = False) -> dict[str, str]:
        """Stable parts that come from an imported card: its long texts, always-on lore, portrait rules."""
        info = scenario.get("information") or {}
        sec: dict[str, str] = {}
        if info.get("system_prompt"):
            sec["card_system"] = "## Card instructions\n" + macro(info["system_prompt"]).strip()
        if info.get("description"):
            sec["card_description"] = "## Card\n" + macro(info["description"]).strip()
        if info.get("personality"):
            sec["card_personality"] = "## Personality\n" + macro(info["personality"]).strip()
        if info.get("scenario"):
            sec["card_scenario"] = "## Scenario\n" + macro(info["scenario"]).strip()
        if always_lore:
            sec["lore_always"] = "## World info\n" + "\n\n".join(macro(e["content"]).strip() for e in always_lore)
        if info.get("example_messages"):
            examples = macro(info["example_messages"]).replace("<START>", "").strip()
            sec["card_examples"] = "## Example of the writing style (not part of the story)\n" + truncate(examples, 3000)
        rules = []
        features = scenario.get("features") or {}
        if info and features.get("relationships", "app") == "app":
            rules.append("Relationships use the app's scale from -100 to +100 shown in the GM notes. Ignore any other "
                         "affinity scale the card mentions (for example -3 to +3) and never write affinity scores yourself.")
        if app_status:
            rules.append("Never write the INFO status block, even if the card asks for it: the app keeps it and shows it to the "
                         "player. Its current values are in the GM notes; follow the card's rules for them in the story.")
        elif info.get("status_every"):
            rules.append("Only write the INFO status block when the GM notes ask for it.")
        pics = portrait_instructions(npcs, scenario.get("mode", "gm_world"))
        if pics and scenario.get("mode", "gm_world") != "character":
            # the app picks who is shown and the mood by itself (portraits.auto_portraits): the format lesson
            # (~180 tokens of the stable part) is not sent; a tag the model writes anyway is still read
            rules.append("Never write image links or URLs: the app shows the character pictures itself.")
        elif pics:  # one-to-one chat: the reply's first line is the mood
            rules.append("Use the portrait format below instead of any image-link format the card describes.")
            sec["portraits"] = pics
        if rules:
            sec["card_overrides"] = "## App rules (they win over the card)\n" + "\n".join(f"- {r}" for r in rules)
        return sec

    @staticmethod
    def _card_volatile(scenario: dict, triggered: list[dict], status_due: bool | None, macro, app_status: str | None = None) -> dict:
        """Per-turn parts from a card: lorebook entries whose keywords came up and the status block."""
        info = scenario.get("information") or {}
        parts: dict[str, str] = {}
        if triggered:
            parts["lore"] = "## World info (relevant right now)\n" + "\n\n".join(
                strip_links(macro(e["content"])).strip() for e in triggered)
        _, template = split_template(info.get("post_history") or "")
        if app_status:
            parts["status"] = "## Status (kept by the app; do not write it)\n" + app_status
        elif template and status_due is not None:
            parts["status_due"] = ("## Status block\nEnd THIS reply with the status block, exactly in this format:\n" + macro(template)
                                   if status_due else "## Status block\nDo not write the INFO status block in this reply.")
        return parts

    @staticmethod
    def _volatile(state, npcs, memories, mode, appearance_hint: str = "", notes: dict | None = None, early: bool = False,
                  compact: bool = False, here: str | None = None) -> str:
        parts = dict(notes or {})
        if mode != "character":
            parts["state"] = "## Current game state\n" + describe_state(state, compact)
        elif describe_scene(state):
            parts["state"] = "## Scene\n" + describe_scene(state)
        rel = describe_relationships(npcs)
        if here is not None:  # same place in the order: it changes about as often
            parts["relationships"] = here
        elif rel:
            parts["relationships"] = "## Relationships with the player\n" + rel
        if memories:
            parts["memories"] = "## Relevant memories\n" + "\n".join(f"- {m['text']}" for m in memories)
        if state.get("setup") == "app" and early:
            parts["creation"] = ("## Character creation\nThe player already created their character (see \"The player's character\"). "
                                 "Do not ask the card's character creation questions; weave their details into the scene naturally.")
        if appearance_hint:
            parts["new_characters"] = f"## New characters\nIf you introduce a new named character this turn, give them: {appearance_hint}."
        return "\n\n".join(parts[k] for k in VOLATILE_ORDER if parts.get(k))

    # ----------------------------------------------------- analysis / summarizing
    def analysis_messages(self, *, scenario: dict, state: dict, npcs: list[dict], exchanges: list[tuple[str, str]],
                          tracker: str = "full", calendar: dict | None = None, status_fields: str = "",
                          resource_line: str = "", language: str = "en", exp_stats: list | None = None,
                          grow_line: str = "") -> list[dict]:
        """Ask the model what changed in the latest exchange(s). `lite` skips HP, gold, items and quests.

        The instructions are short and the same every turn of a game (the engine reuses them); what changes goes in
        the message with the exchange."""
        mode = scenario.get("mode", "gm_world")
        full = tracker == "full"
        lines = ["You track changes in a text roleplay; you do not write story. Reply with ONE JSON object listing only what "
                 "HAPPENED in the exchange; offers, prices, plans and threats are not changes. Never invent: "
                 'when nothing changed use 0, "" or [].']
        if language == "pt-BR":  # the update lines under each reply are read by the player
            lines.append("Write free-text values in Brazilian Portuguese (pt-BR); keep existing names as they are.")
        if full:
            lines += ["- hp_change: net change to the player's HP.",
                      "- quests: started, updated or finished (title, status active|completed|failed, notes).",
                      "- new_locations: places first mentioned (name, description, connects_to)."]
        lines.append("- location: the player's new place if they moved.")
        if calendar:  # the app keeps the clock and the appointments
            if calendar.get("climate", "temperate") == "none":
                lines.append("- weather: only if it changed.")
        else:
            lines.append("- time, weather: only if they changed.")
        lines += [
            "- relationship_changes: what the PLAYER did to a character who saw it (npc, event, short "
            "reason). Events: " + ", ".join(reputation.EVENTS) + ".",
            "- character_notes: a promise, debt, secret, deal or grudge that really happened (npc, note).",
            "- memories: 0-2 short facts worth remembering long-term, with names (text, importance 1-5, characters).",
        ]
        if exp_stats:
            lines.append("- exp_events: only what the player DID in these exchanges: study (lessons, reading, research), "
                         "training (practice, alone or taught), breakthrough (a sudden leap in power). stat: the one it "
                         "improved, of " + ", ".join(exp_stats) + ". Plans and talk do not count.")

        if full:
            now = [f"HP {state['player']['hp']['current']}/{state['player']['hp']['max']}. "
                   f"Location: {state.get('location') or 'unknown'}."]
        else:
            now = [f"Current location: {state.get('location') or 'unknown'}."]
        heard = " ".join(f"{u} {r}" for u, r in exchanges).lower()
        named = [n["name"] for n in npcs if any(w in heard for w in n["name"].lower().split() if len(w) > 2)]
        now.append("Known characters here: " + (", ".join(named[:12]) or "none") + ".")
        now += [x for x in (status_fields, resource_line, grow_line) if x]
        speaker = "CHARACTER" if mode == "character" else "GAME MASTER"
        parts = []
        for i, (user_text, reply) in enumerate(exchanges, 1):
            label = f"EXCHANGE {i}\n" if len(exchanges) > 1 else ""
            parts.append(f"{label}PLAYER:\n{truncate(user_text, 600)}\n\n{speaker}:\n{truncate(reply, 1600)}")
        user = "\n".join(now) + "\n\n" + "\n\n".join(parts) + "\n\nOutput the JSON object now."
        return [{"role": "system", "content": "\n".join(lines)}, {"role": "user", "content": user}]

_APPEARANCE_SCHEMA = {
    "type": "object",
    "properties": {k: {"type": "string"} for k in ("race", "hair", "eyes", "build", "skin", "outfit", "extra")},
    "required": ["race", "hair", "eyes", "build", "skin", "outfit", "extra"],
}
_ITEM = {"type": "object", "properties": {"name": {"type": "string"}, "qty": {"type": "integer"}}, "required": ["name", "qty"]}

ANALYSIS_SCHEMA = {
    "type": "object",
    "properties": {
        "hp_change": {"type": "integer"},
        "gold_change": {"type": "integer"},
        "inventory_add": {"type": "array", "items": _ITEM},
        "inventory_remove": {"type": "array", "items": _ITEM},
        "quests": {"type": "array", "items": {"type": "object", "properties": {"title": {"type": "string"}, "status": {"type": "string"}, "notes": {"type": "string"}}, "required": ["title", "status", "notes"]}},
        "location": {"type": "string"},
        "time": {"type": "string"},
        "weather": {"type": "string"},
        "scene_mood": {"type": "string", "enum": list(MOODS)},
        "new_locations": {"type": "array", "items": {"type": "object", "properties": {"name": {"type": "string"}, "description": {"type": "string"}, "connects_to": {"type": "array", "items": {"type": "string"}}}, "required": ["name", "description", "connects_to"]}},
        "relationship_changes": {"type": "array", "items": {"type": "object", "properties": {"npc": {"type": "string"}, "event": {"type": "string", "enum": list(reputation.EVENTS)}, "reason": {"type": "string"}}, "required": ["npc", "event", "reason"]}},
        "new_npcs": {"type": "array", "items": {"type": "object", "properties": {"name": {"type": "string"}, "description": {"type": "string"}, "personality": {"type": "string"}, "appearance": _APPEARANCE_SCHEMA}, "required": ["name", "description", "personality", "appearance"]}},
        "memories": {"type": "array", "items": {"type": "object", "properties": {"text": {"type": "string"}, "importance": {"type": "integer"}, "characters": {"type": "array", "items": {"type": "string"}}}, "required": ["text", "importance", "characters"]}},
        "character_notes": {"type": "array", "items": {"type": "object", "properties": {"npc": {"type": "string"}, "note": {"type": "string"}}, "required": ["npc", "note"]}},
    },
    "required": ["hp_change", "gold_change", "inventory_add", "inventory_remove", "quests", "location", "time", "weather", "scene_mood",
                 "new_locations", "relationship_changes", "new_npcs", "memories", "character_notes"],
}

_LITE_KEYS = ("location", "time", "weather", "scene_mood", "relationship_changes", "new_npcs", "memories", "character_notes")
ANALYSIS_SCHEMA_LITE = {
    "type": "object",
    "properties": {k: ANALYSIS_SCHEMA["properties"][k] for k in _LITE_KEYS},
    "required": list(_LITE_KEYS),
}


# The most the model may write, so a turn's tracking stays short (it writes about 14 tokens a second on an RX 580).
_MAX_ITEMS = {"relationship_changes": 3, "memories": 2, "character_notes": 1, "new_npcs": 2,
              "status_changes": 4, "exp_events": 2, "system_changes": 3, "resource_changes": 3, "inventory_add": 4, "inventory_remove": 4,
              "quests": 2, "new_locations": 2, "characters": 4, "connects_to": 3}
_MAX_CHARS = {"reason": 80, "text": 140, "note": 120, "description": 120, "personality": 80, "notes": 100, "location": 60,
              "time": 30, "weather": 30, "name": 40, "npc": 40, "field": 40, "value": 60, "title": 60,
              "race": 20, "hair": 30, "eyes": 20, "build": 20, "skin": 20, "outfit": 50, "extra": 40}


def _bounded(schema: dict, key: str = "") -> dict:
    out = dict(schema)
    if out.get("type") == "object":
        out["properties"] = {k: _bounded(v, k) for k, v in out.get("properties", {}).items()}
    elif out.get("type") == "array":
        out["items"] = _bounded(out["items"], key)
        out["maxItems"] = _MAX_ITEMS.get(key, out.get("maxItems", 4))
    elif out.get("type") == "string" and "enum" not in out:
        out["maxLength"] = _MAX_CHARS.get(key, 40)
    return out


def analysis_schema(tracker: str, calendar: bool = False, status: bool = False, resources: bool = False,
                    systems: bool = False, exp_stats: list | None = None, places: bool = False, only: set | None = None,
                    grow_stats: list | None = None) -> dict:
    """`only`: the questions to ask this time (None = all). What code keeps is never asked."""
    shape = _analysis_shape(tracker, calendar, status, resources, systems)
    if exp_stats:  # EXP outside fights (app/fights.py): the model picks from lists, never a number
        item = {"type": "object", "properties": {"event": {"type": "string", "enum": list(EXP_EVENTS)},
                                                 "stat": {"type": "string", "enum": list(exp_stats)}},
                "required": ["event", "stat"]}
        shape = {**shape, "properties": {**shape["properties"], "exp_events": {"type": "array", "items": item}},
                 "required": [*shape["required"], "exp_events"]}
    if grow_stats:  # app/levels.py: stat, direction and size from lists; the app adds the step
        from .levels import schema as stat_schema
        shape = {**shape, "properties": {**shape["properties"], "stat_changes": stat_schema(grow_stats)},
                 "required": [*shape["required"], "stat_changes"]}
    gone = {"scene_mood", "gold_change", "inventory_add", "inventory_remove", "new_npcs"} | ({"location"} if places else set())
    if only is not None:
        gone |= set(shape["properties"]) - only
    shape = {**shape, "properties": {k: v for k, v in shape["properties"].items() if k not in gone},
             "required": [k for k in shape["required"] if k not in gone]}
    return _bounded(shape)


def _analysis_shape(tracker: str, calendar: bool, status: bool, resources: bool, systems: bool) -> dict:
    base = ANALYSIS_SCHEMA if tracker == "full" else ANALYSIS_SCHEMA_LITE
    if not calendar and not status and not resources and not systems:
        return base
    props = dict(base["properties"])
    required = list(base["required"])
    if calendar:
        props.pop("time", None)
        required.remove("time")
    if status:
        props["status_changes"] = {"type": "array", "items": {"type": "object", "properties": {
            "field": {"type": "string"}, "value": {"type": "string"}}, "required": ["field", "value"]}}
        required.append("status_changes")
    if resources:
        props["resource_changes"] = {"type": "array", "items": {"type": "object", "properties": {
            "resource": {"type": "string"}, "delta": {"type": "integer"}, "reason": {"type": "string"}},
            "required": ["resource", "delta", "reason"]}}
        required.append("resource_changes")
    if systems:  # the card's own sheet kept by the app (app/systems.py)
        props["system_changes"] = {"type": "array", "items": {"type": "object", "properties": {
            "stat": {"type": "string"}, "delta": {"type": "integer"}, "value": {"type": "string"}, "buy": {"type": "string"},
            "gain": {"type": "string"}, "step": {"type": "string"}}}}
        required.append("system_changes")
    return {"type": "object", "properties": props, "required": required}


AEDO_MARK = "\u2712 "  # lines the Aedo added to a character's notes start with ✒


def notes_section(npcs: list[dict], recent: list[str], limit: int = 1200) -> str:
    """Notes (the player's and the Aedo's) about characters who are in the scene right now.

    Characters that are always in the prompt already carry their notes; this covers the ones that reach the model
    only through the lorebook (big casts), so a promise or a grudge is not forgotten."""
    text = " ".join(recent).lower()
    out, used = [], 0
    for n in npcs:
        if n.get("in_prompt", True) or not (n.get("notes") or "").strip():
            continue
        first = n["name"].split()[0].lower()
        if n["name"].lower() not in text and not re.search(rf"\b{re.escape(first)}\b", text):
            continue
        line = f"{n['name']}: " + "; ".join(x.strip().lstrip("\u2712").strip() for x in n["notes"].splitlines() if x.strip())
        line = truncate(line, 400)
        if used + len(line) > limit:
            break
        out.append(line)
        used += len(line)
    return ("## Notes about characters in this scene (promises, debts, feelings: keep them in mind)\n" + "\n".join(out)) if out else ""
