"""The game loop. One call to `send()` is one full turn:

    player message -> retrieve memories + pick skills -> build prompt -> stream the reply
    -> save -> (optional) extract state changes + memories -> (optional) refresh summary

Everything is yielded as small event dicts so the API layer can stream them to the browser.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import random
import re
import time
from contextlib import aclosing
from typing import AsyncIterator

from .appearance import appearance_line, appearance_seed
from .checks import find_checks
from . import arsenal, canon, cardextras, cardstats, combat, fights, guard, levels, loot, npcfill, aedo_desk, pacing, reputation, resources, routes, runtime, sheetchat, systems
from .places import NARRATED, destination, find_place, known, place_picture
from .shop import find_offers, is_trade
from . import statusbook
from .signals import CLOCK_WORDS, WEATHER_WORDS, CATCH_UP, exchange_minutes, offer_names, questions
from .cards import resolve_features
from .config import SettingsStore
from .conversations import ConversationRepository, NotFound
from .dice import DiceError, DiceRoller
from .llm import LLMError
from .jukebox import scene_mood
from .scenes import new_seed, picture_url, pixai_url, write_prompt
from .lorebook import select_entries
from .compiler import applied as compiled_card
from .memory import MemoryManager
from .portraits import process_reply
from .prompts import PromptBuilder, analysis_schema, reply_token_limit, relationship_label
from .skills import SkillManager
from .state import apply_state_updates, normalize_updates
from .status import split_template
from .writing import is_gm_message, strip_thoughts, ROLL_COMMAND, WAIT_COMMAND
from .util import clamp, estimate_tokens, extract_json, set_chars_per_token, truncate
from . import codetrack, scene, worldtime

log = logging.getLogger("rpg.engine")

DEFAULT_TITLES = ("", "Freeform adventure")


def scene_names(npcs: list[dict], *texts: str) -> list[str]:
    """Characters that look like they are in the scene: their name (or a part of it) is in the recent text."""
    blob = " ".join(t for t in texts if t).lower()
    words = set(re.findall(r"[^\W_]{3,}", blob))
    names = []
    for n in npcs:
        if not n["active"]:
            continue
        low = n["name"].lower()
        if low in blob or any(tok in words for tok in re.findall(r"[^\W_]{4,}", low)):
            names.append(n["name"])
    return names


PREPARE_KINDS = ("combat", "time_skip", "trade", "ability", "rest")
_APP_MARKS = ("⚔", "🎲", "✨", "🛒", "💰", "⏳", "🛌", "🏁")


def strip_app_line(content: str, meta: dict) -> str:
    """The player's own words of a message the app added a result to (dice, purchase, time skip)."""
    line = (meta or {}).get("app_line") or ""
    if line and line in content:
        return content.replace(line, "").strip()
    # older messages: drop the paragraphs that start with one of the app's marks
    keep = [p for p in content.split("\n\n") if not p.strip().startswith(_APP_MARKS)]
    return "\n\n".join(keep).strip()


NOTES_LIMIT = 1500


def add_note(repo, npc: dict, note: str) -> bool:
    """Append one of the Aedo's notes to a character (skipping repeats; his oldest notes go first when it gets long)."""
    from .prompts import AEDO_MARK

    lines = [x for x in (npc.get("notes") or "").splitlines() if x.strip()]
    key = re.sub(r"\W+", " ", note.lower()).strip()
    if any(re.sub(r"\W+", " ", x.lower()).strip().endswith(key) for x in lines):
        return False
    lines.append(AEDO_MARK + note)
    while len("\n".join(lines)) > NOTES_LIMIT:
        old = next((i for i, x in enumerate(lines) if x.startswith(AEDO_MARK)), None)
        if old is None or old == len(lines) - 1:
            break
        lines.pop(old)
    repo.update_npc(npc["id"], notes="\n".join(lines))
    return True


def trim_incomplete(text: str) -> str:
    """If the reply was cut off by the length limit, go back to the last finished sentence."""
    t = text.strip()
    if not t or t[-1] in ".!?\u2026\"'\u201d\u2019*)]_`~":
        return t
    ends = list(re.finditer(r"[.!?\u2026][\"'\u201d\u2019*)\]_]*(?=\s|$)", t))
    if ends and ends[-1].end() >= len(t) * 0.4:
        return t[: ends[-1].end()].rstrip()
    return t


HALF_TAG = re.compile(r"\[\[[^\]\n]*\]?$")  # "[[fig" left by a reply that was cut off


def has_words(reply: str) -> bool:
    """Something is left once the app's notes and a tag that was never closed are taken out."""
    return bool(HALF_TAG.sub("", canon.cut_notes(reply).strip()).strip())


def stop_words(player_name: str) -> list[str]:
    """Where the model must stop: it never writes the player's turn, nor copies the app's notes."""
    return [f"\n{player_name or 'Player'}:", "\nPlayer:", "\nUser:", "\n[GM notes", "\n[[GM notes"]


def with_notes(messages: list[dict], notes: list[str]) -> list[dict]:
    """The prompt with `notes` as the last of this turn's private notes (read last, so followed best)."""
    out = list(messages)
    for i in range(len(out) - 1, -1, -1):
        text = out[i]["content"]
        if "[End of GM notes]" in text:
            head, tail = text.rsplit("[End of GM notes]", 1)
            out[i] = {**out[i], "content": head + "\n".join(notes) + "\n[End of GM notes]" + tail}
            return out
    out[-1] = {**out[-1], "content": out[-1]["content"] + "\n\n[GM notes - private]\n" + "\n".join(notes)}
    return out


def with_latest_status(history: list[dict]) -> list[dict]:
    """The model sees only the newest status block (older ones would waste hundreds of tokens)."""
    out = [dict(h) for h in history]
    for h in reversed(out):
        if h["role"] == "assistant" and h.get("meta", {}).get("status"):
            h["content"] = f"{h['content']}\n\n{h['meta']['status']}"
            break
    return out


CONTINUE_PROMPT = ("[Continue your last reply exactly where it stopped. Do not repeat or summarize what you already "
                   "wrote, do not start over, and do not act for the player. Stop when it is the player's turn again.]")



KEPT_PREFIXES = 3  # games whose beginning stays saved on disk
FOLD_DOWN_TO = 0.5  # of the story's room: folding deeper means rereading the prompt less often
MIN_FOLD = 4       # messages folded into the summary at once when the story's room is what ran out


class BusyError(Exception):
    """The conversation is generating a reply right now."""


END_LINE = re.compile(r"^\s*[*_#\s]*(?:THE END|FIM)[.!*_\s]*$", re.I | re.M)


def story_ended(reply: str) -> bool:
    """The Aedo closed the story with its last line "THE END" (or "FIM"), as the card's ending section asks."""
    lines = [ln for ln in (reply or "").strip().splitlines() if ln.strip()]
    return bool(lines) and bool(END_LINE.match(lines[-1]))


def counted_bars(fight_rules: dict, state: dict) -> set:
    """Fields the app counts under an EXP table: bars already filled (an empty one may still be filled once) and the
    battle counters."""
    sheet = state.get("card_status") or {}
    bars = {s for s in fight_rules["stats"] if statusbook.PROGRESS.match(str(sheet.get(s) or "").strip())}
    return bars | {v for v in fight_rules["log"].values() if v}


def involved_changes(changes: list[dict], exchanges: list[tuple[str, str]]) -> list[dict]:
    """Relationship changes only for characters who are in the exchange (named in the reply or in what the player
    said or did, not only in the player's 'thoughts') and only with a reason. Anything else is dropped."""
    # where the character can be: the story's reply, or the player's own words and actions (not their 'thoughts')
    seen = " ".join(re.sub(r"(?<!\w)'[^'\n]+'(?!\w)", " ", u) + " " + r for u, r in exchanges).lower()
    out = []
    for rc in changes:
        name = str(rc.get("npc") or "").strip()
        parts = [p for p in re.split(r"\W+", name.lower()) if len(p) > 2]
        if not str(rc.get("reason") or "").strip() or not parts:
            continue
        if not any(re.search(rf"\b{re.escape(p)}\b", seen) for p in parts):
            continue  # not in the scene: only talked about elsewhere, or only in the player's thoughts
        out.append(rc)
    return out


class ChatEngine:
    def __init__(self, repo: ConversationRepository, settings: SettingsStore, llm, memory: MemoryManager,
                 skills: SkillManager, dice: DiceRoller, rulebooks=None):
        self.cantos = None  # set by Services (chapters, recap, map bag)
        self.repo = repo
        self.settings = settings
        self.llm = llm
        self.memory = memory
        self.skills = skills
        self.dice = dice
        self.rulebooks = rulebooks
        self.prompts = PromptBuilder()
        self.rng = random.Random()
        self._locks: dict[int, asyncio.Lock] = {}

    def _lock(self, conv_id: int) -> asyncio.Lock:
        return self._locks.setdefault(conv_id, asyncio.Lock())

    _warming: dict = {}
    runtime = None  # the built-in engine manager (set by Services)
    _prefix: tuple | None = None  # (engine start, saved beginning) the story's memory slot holds
    _saved_prefixes: set = set()

    # ------------------------------------------------------------------ public
    async def send(self, conv_id: int, text: str, prepare=None, kind: str = "app") -> AsyncIterator[dict]:
        """`prepare(state) -> (state, text)` runs inside the turn lock before the message is saved (used by
        combat: the app rolls and changes the state, then the result is sent to the GM as this message)."""
        try:
            self.repo.get(conv_id)
        except NotFound as exc:
            yield {"type": "error", "message": str(exc)}
            return
        text = (text or "").strip()
        if not text and prepare is None:
            yield {"type": "error", "message": "Empty message."}
            return
        lock = self._lock(conv_id)
        if lock.locked():
            yield {"type": "error", "message": "This conversation is still busy with the previous turn."}
            return
        async with lock:
            redo = aedo_desk.CORRECTION.match(text) if prepare is None else None
            if redo:
                async with aclosing(self._correction(conv_id, redo.group(1))) as turn:
                    async for event in turn:
                        yield event
                return
            if ROLL_COMMAND.match(text):
                try:
                    rolled = self.dice.roll(text[5:].strip() or "1d20")
                except DiceError as exc:
                    yield {"type": "error", "message": str(exc)}
                    return
                note = ""
                yield {"type": "dice", "roll": rolled.to_dict()}
                text = rolled.text + note
            meta = None
            if prepare is None:
                answer = self._by_app(conv_id, text)
                if answer:  # a command the app answers by itself: no AI, nothing enters the story
                    for event in answer:
                        yield event
                    return
                hit = cardextras.command(self.repo.get(conv_id)["scenario"], text,
                                         (self.repo.get_state(conv_id).get("player") or {}).get("name", ""))
                if hit:  # one of the card's own "/" commands: its prompt is what is sent
                    text, meta = hit[0], {"command": hit[1]}
            if prepare is None:
                try:
                    prepare, text = self._time_skip(conv_id, text)
                except ValueError as exc:
                    yield {"type": "error", "message": str(exc)}
                    return
                kind = "time_skip"
            if prepare is not None:
                before = self.repo.capture_snapshot(conv_id)  # undo/rewind of this turn also undoes the dice results
                try:
                    new_state, line = prepare(self.repo.get_state(conv_id))
                except ValueError as exc:
                    yield {"type": "error", "message": str(exc)}
                    return
                self.repo.save_state(conv_id, new_state)
                text = f"{text}\n\n{line}".strip() if text else line
                meta = {"snapshot": before, kind: True, "app_line": line}
                yield {"type": "state", "state": new_state, "npcs": self.repo.list_npcs(conv_id), "changes": []}
            meta, paid = self._player_marks(conv_id, text, meta, skills=prepare is None)
            if paid:
                yield {"type": "state", "state": paid, "npcs": self.repo.list_npcs(conv_id), "changes": []}
            if text and not text.startswith("/"):
                st_now = self.repo.get_state(conv_id)
                scenario = self.repo.get(conv_id)["scenario"]
                if combat.active(scenario, st_now):  # app/combat.py: the app measures the fight before the reply
                    meta = self._combat_turn(conv_id, scenario, text, meta)
                elif (st_now.get("fight") or {}).get("active") and self._fight_rules(scenario):
                    before = (meta or {}).get("snapshot") or self.repo.capture_snapshot(conv_id)
                    if fights.count_turn(st_now, text):  # a fight the Aedo forgot to close: it fades out
                        gone = fights.drop(st_now)
                        meta = {**(meta or {}), "fight_lines": [gone]} if gone else meta
                    self.repo.save_state(conv_id, st_now)
                    meta = {**(meta or {}), "snapshot": before}
            meta, moved = self._scene_before(conv_id, text, meta)  # app/scene.py: who is here, before the prompt
            user_msg = self.repo.add_message(conv_id, "user", text, meta)
            self._auto_title(conv_id, text)
            yield {"type": "user_message", "message": user_msg}
            if moved:
                yield {"type": "state", "state": moved, "npcs": self.repo.list_npcs(conv_id), "changes": []}
            async with aclosing(self._reply(conv_id, user_msg)) as turn:
                async for event in turn:
                    yield event
        self._warm_later(conv_id)  # the new reply joins the story's memory while the player reads it

    def _player_marks(self, conv_id: int, text: str, meta: dict | None, skills: bool = True) -> tuple[dict | None, dict | None]:
        """What a typed message does before the reply: a skill named in it is paid ("I use my soul forge") and a
        [named technique] is kept. Returns the message's meta, with the undo copy, and the state when a cost was paid."""
        if not text or text.startswith("/"):
            return meta, None
        paid = None
        if skills and not resources.is_ability(text):
            st = self.repo.get_state(conv_id)
            named = resources.skills_in_text(text, st.get("abilities") or [])
            if named:
                before = (meta or {}).get("snapshot") or self.repo.capture_snapshot(conv_id)
                used = resources.use_named_skills(st, named)
                self.repo.save_state(conv_id, st)
                meta, paid = {**(meta or {}), "snapshot": before, "skills_used": used}, st
        if self._arsenal_on(conv_id):
            st = self.repo.get_state(conv_id)
            before = (meta or {}).get("snapshot") or self.repo.capture_snapshot(conv_id)
            moves = arsenal.note_player(st, text)  # "[Chou no Mai - Manabiki]": the player's technique is kept
            if moves:
                self.repo.save_state(conv_id, st)
                meta = {**(meta or {}), "snapshot": before, "moves": moves}
        return meta, paid

    def _combat_turn(self, conv_id: int, scenario: dict, text: str, meta: dict | None) -> dict | None:
        """The measured styles' part of a turn: the message's meta, with the undo copy when the game changed."""
        before = (meta or {}).get("snapshot") or self.repo.capture_snapshot(conv_id)
        state = self.repo.get_state(conv_id)
        changed, faded = combat.turn(scenario, state, self.repo.list_npcs(conv_id), text, self.rng)
        if not changed:
            return meta
        self.repo.save_state(conv_id, state)
        meta = {**(meta or {}), "snapshot": before}
        if faded and self._fight_rules(scenario):  # said under the reply only where fights already were
            meta["fight_lines"] = [faded]
        return meta

    # ------------------------------------------------------- who is in the scene (app/scene.py)
    def _scene_on(self, conv_id: int) -> bool:
        return scene.enabled(self.settings.all(), self.repo.get(conv_id)["scenario"], self.repo.list_npcs(conv_id))

    def _scene_names(self, conv_id: int) -> list[str]:
        return [n["name"] for n in self.repo.list_npcs(conv_id) if n.get("active", True)]

    def _present(self, conv_id: int, state: dict) -> dict:
        """The list as it stands; a game without one starts from the opening or the last reply."""
        if isinstance(state.get("present"), dict):
            return state["present"]
        story = aedo_desk.without_ooc(self.repo.list_messages(conv_id))
        last = next((m["content"] for m in reversed(story) if m["role"] == "assistant"), "")
        return scene.start(last, self._scene_names(conv_id))

    def _scene_people(self, conv_id: int, present: dict, npcs: list[dict], coming: dict | None = None) -> list[dict]:
        """Who is here, with the goal the card gives them; a stranger is one only the schedule brought."""
        scenario = self.repo.get(conv_id)["scenario"]
        card = scenario.get("npcs") or []
        goals = {str(n.get("name", "")).lower(): n.get("goal") for n in card}
        brought = set(present.get("agenda") or [])
        state = self.repo.get_state(conv_id)
        if coming:  # what this very message is changing counts already
            state["card_status"] = {**(state.get("card_status") or {}), **coming}
        day = worldtime.day_number(scenario, state)
        known = {f.lower() for f in (scenario.get("route") or {}).get("focus") or []}  # this start begins with them
        early = {str(n.get("name", "")).lower() for n in card if int(n.get("from_day") or 0) > day} - known  # not arrived yet
        early |= {str(n.get("name", "")).lower() for n in card
                  if n.get("only_if") and not routes.holds(n["only_if"], state)}
        return [{**n, "goal": goals.get(n["name"].lower()), "stranger": n["name"] in brought and not n.get("met", True)}
                for n in scene.people(present, npcs) if n["name"].lower() not in early]

    def _scheduled(self, conv_id: int, present: dict, scenario: dict, state: dict) -> dict:
        """The card's schedules: off without places, and while a planned scene of the start is running."""
        places = scenario.get("places") or []
        card_npcs = scenario.get("npcs") or []
        if not places or not any(n.get("schedule") for n in card_npcs):
            return present
        known = (compiled_card(scenario).get("information") or {}).get("description") or ""
        if routes.planned_scene(scenario.get("route"), state, known):
            return present
        cal = scenario.get("calendar") or {}
        day, _, part = scene.when(cal, state)
        location = state.get("location", "")
        at = [location, str(day) if part else "", part]
        due = scene.scheduled(card_npcs, self.repo.list_npcs(conv_id), places, location, cal, state)
        return scene.apply_schedule(present, due, at)

    def scene_view(self, conv_id: int) -> dict | None:
        """The "In the scene" line; None when the director is off for this game."""
        if not self._scene_on(conv_id):
            return None
        present = self._present(conv_id, self.repo.get_state(conv_id))
        return {"here": [n["name"] for n in scene.people(present, self.repo.list_npcs(conv_id))]}

    def edit_scene(self, conv_id: int, add: str | None = None, remove: str | None = None) -> dict:
        """The player's correction on the "In the scene" line."""
        if self.is_busy(conv_id):
            raise BusyError("Wait for the current reply to finish.")
        if not self._scene_on(conv_id):
            raise ValueError("The scene director is off for this game.")
        names = self._scene_names(conv_id)
        if not (add or remove) or any(n and n not in names for n in (add, remove)):
            raise ValueError("That character is not in this game, or is hidden from the scene.")
        state = self.repo.get_state(conv_id)
        state["present"] = scene.edit(self._present(conv_id, state), add=add, remove=remove)
        self.repo.save_state(conv_id, state)
        return state

    def _scene_before(self, conv_id: int, content: str, meta: dict | None) -> tuple[dict | None, dict | None]:
        """The player's message moves the scene (and the player) before the prompt is built.
        Returns the message's meta, with the undo copy when something changed, and the new state then."""
        if is_gm_message(content) or content.startswith("/") or not self._scene_on(conv_id):
            return meta, None
        scenario = self.repo.get(conv_id)["scenario"]
        state = self.repo.get_state(conv_id)
        before = (meta or {}).get("snapshot") or self.repo.capture_snapshot(conv_id)
        was = json.dumps(state, sort_keys=True)
        present = self._present(conv_id, state)
        own = strip_app_line(content, meta or {})
        skipped = bool((meta or {}).get("time_skip") or (meta or {}).get("rest")) or content.startswith(("\u23f3", "\U0001F6CC"))
        places = scenario.get("places") or []
        moved = scene.moved_to(places, own, state.get("location", ""))
        if moved:
            meta = {**(meta or {}), "moved_from": state.get("location", ""), "moved_to": moved}
            state["location"] = moved
        present = scene.apply_player(present, own, self._scene_names(conv_id), places, moved=moved, skipped=skipped)
        state["present"] = self._scheduled(conv_id, present, scenario, state)
        if json.dumps(state, sort_keys=True) == was:
            return meta, None
        self.repo.save_state(conv_id, state)
        return {**(meta or {}), "snapshot": before}, state

    def _scene_after(self, conv_id: int, user_text: str, reply: str) -> dict | None:
        """The reply moves the scene: the new state, or None when nothing changed. The reply's undo copy was
        taken before this (_settle_reply)."""
        if not self._scene_on(conv_id):
            return None
        state = self.repo.get_state(conv_id)
        present = scene.apply_reply(self._present(conv_id, state), user_text, reply, self._scene_names(conv_id))
        if present == state.get("present"):
            return None
        state["present"] = present
        self.repo.save_state(conv_id, state)
        return state

    def _scene_fixed(self, conv_id: int) -> dict:
        return (self.repo.get_state(conv_id).get("present") or {}).get("fixed") or {}

    def _scene_reapply(self, conv_id: int, fixed: dict) -> None:
        """A reply written again keeps the corrections made after it."""
        if not fixed:
            return
        state = self.repo.get_state(conv_id)
        state["present"] = scene.reapply(self._present(conv_id, state), fixed)
        self.repo.save_state(conv_id, state)

    def _fight_rules(self, scenario: dict) -> dict:
        """Fight EXP rules from the card's ticked rule sets (role-play cards only; {} = fights are left to the story)."""
        if not self.rulebooks or not scenario.get("rulebooks") or resolve_features(scenario)["kind"] != "roleplay":
            return {}
        try:
            return fights.normalize(self.rulebooks.fight_rules(self.rulebooks.ready_ids(scenario["rulebooks"])))
        except Exception:  # noqa: BLE001 - a broken rule set never stops a turn
            return {}

    @staticmethod
    def _day(scenario: dict, state: dict) -> int:
        cal = scenario.get("calendar") or {}
        if not cal.get("enabled") or not cal.get("months"):
            return 0
        try:
            return worldtime.day_index(cal, worldtime.clock_of(state))
        except Exception:  # noqa: BLE001
            return 0

    def _arsenal_on(self, conv_id: int) -> bool:
        """Named techniques are kept on role-play cards."""
        return resolve_features(self.repo.get(conv_id)["scenario"])["kind"] == "roleplay"

    _tasks: set = set()

    _summarizing: set = set()

    def _background(self, coro) -> None:
        try:
            task = asyncio.get_running_loop().create_task(coro)
        except RuntimeError:
            coro.close()
            return
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def _warm_later(self, conv_id: int) -> None:
        if self.settings.get("ai_engine") != "builtin" or conv_id in self._summarizing:
            return  # a summary in progress warms the story itself when it is done
        self._background(self.warm(conv_id))

    async def _summarize_then_warm(self, conv_id: int, settings: dict, room: int | None = None) -> None:
        try:
            await self._maybe_summarize(conv_id, settings, room)
        except Exception as exc:  # the summary is tried again after the next reply
            log.warning("Summary failed: %s", exc)
        finally:
            self._summarizing.discard(conv_id)
        if settings.get("ai_engine") == "builtin":
            await self.warm(conv_id)

    async def _aedo_answer(self, conv_id: int, user_msg: dict) -> AsyncIterator[dict]:
        """A short answer out of character, from its own small prompt (the story's memory slot is not touched)."""
        t_start = time.perf_counter()
        settings = self.settings.all()
        conv = self.repo.get(conv_id)
        scenario = conv["scenario"]
        language = scenario.get("language") or settings.get("response_language", "en")
        fix = aedo_desk.FIX.match(user_msg["content"].strip())
        if fix:  # "/fix Ilse is the Oracle": kept as a story fact, no model needed
            st = self.repo.get_state(conv_id)
            fact = aedo_desk.save_fact(st, fix.group(1))
            self.repo.save_state(conv_id, st)
            msg = self.repo.add_message(conv_id, "assistant", f"📌 Kept as a story fact: {fact}", {"ooc": True})
            yield {"type": "state", "state": st, "npcs": self.repo.list_npcs(conv_id), "changes": []}
            yield {"type": "assistant_message", "message": self.repo.get_message(msg["id"])}
            return
        messages = aedo_desk.build_messages(
            scenario=cardextras.for_sheet(compiled_card(scenario), self.repo.get_state(conv_id), self.repo.list_npcs(conv_id)),
            state=self.repo.get_state(conv_id), npcs=self.repo.list_npcs(conv_id),
            summary=conv["summary"], history=self.repo.list_messages(conv_id, after_id=conv["summary_upto"])[:-1],
            question=user_msg["content"], language=language, player_lore=conv.get("player_lore"),
            instruction=bool(user_msg["meta"].get("command")))
        partial: list[str] = []
        t_first = None
        try:
            async with aclosing(self.llm.stream_chat(messages, max_tokens=900, temperature=0.2)) as pieces:
                async for piece in pieces:
                    t_first = t_first or time.perf_counter()
                    partial.append(piece)
                    yield {"type": "token", "text": piece}
        except LLMError as exc:
            yield {"type": "error", "message": str(exc)}
            return
        reply = "".join(partial).strip()
        if not reply:
            yield {"type": "error", "message": "The model returned nothing. Try again."}
            return
        reply = aedo_desk.drop_fact_lines(reply)  # only /fix and /correction save facts: never the model's own words
        meta: dict = {"ooc": True}
        if settings.get("show_timing", True):
            meta["timing"] = {"first_word_s": round((t_first or time.perf_counter()) - t_start, 1),
                              "total_s": round(time.perf_counter() - t_start, 1)}
        msg = self.repo.add_message(conv_id, "assistant", reply, meta)
        yield {"type": "assistant_message", "message": self.repo.get_message(msg["id"])}

    def _time_skip(self, conv_id: int, text: str):
        """(prepare, text) for '/wait …' or 'I sleep until morning' in a game with a calendar, else (None, text)."""
        scenario = self.repo.get(conv_id)["scenario"]
        cal = scenario.get("calendar") or {}
        if not cal.get("enabled") or not cal.get("months"):
            if WAIT_COMMAND.match(text):
                raise ValueError("This card has no calendar. Turn it on in the card editor (Calendar) to use /wait.")
            return None, text
        state = self.repo.get_state(conv_id)
        found = worldtime.parse_skip(cal, text, worldtime.clock_of(state))
        if not found:
            return None, text
        minutes, spec = found

        def prepare(st):
            before = worldtime.clock_of(st)
            worldtime.advance(st, cal, minutes)
            st["date_label"] = worldtime.format_now(cal, worldtime.clock_of(st))
            passed = worldtime.events_between(st, cal, before, worldtime.clock_of(st))
            note = worldtime.skip_note(cal, before, worldtime.clock_of(st), passed, spec, (st.get("clock") or {}).get("seed", 0))
            back = []
            rest = resources.rest_kind(minutes)
            if rest:  # resting refills the pools (each has its own rule)
                back += resources.regenerate(st, rest)
            if rest == "long_rest":
                hp = st["player"]["hp"]
                if hp["current"] < hp["max"]:
                    hp["current"] = hp["max"]
                    back.append(f"HP {hp['max']}/{hp['max']}")
            days = worldtime.day_index(cal, worldtime.clock_of(st)) - worldtime.day_index(cal, before)
            back += resources.regenerate(st, "day", days)
            if back:
                note += " Recovered: " + ", ".join(dict.fromkeys(back)) + "."
            self._turn_fields(scenario, st, before=self._told_lately(conv_id))
            return st, note

        return prepare, ("" if WAIT_COMMAND.match(text) else text)

    async def _correction(self, conv_id: int, text: str) -> AsyncIterator[dict]:
        """/correction: the last story reply is dropped and written again with the player's fix, which is also kept as
        a story fact. Runs inside the turn lock."""
        messages = self.repo.list_messages(conv_id)
        last = messages[-1] if messages else None
        if not last or last["role"] != "assistant" or last["meta"].get("ooc") or last["meta"].get("opening"):
            yield {"type": "error", "message": "There is no story reply to correct yet. Use /fix to keep a fact."}
            return
        fixed = self._scene_fixed(conv_id)
        self._rollback_message(conv_id, last)
        self._scene_reapply(conv_id, fixed)
        user = self.repo.last_message(conv_id)
        if not user or user["role"] != "user":
            yield {"type": "error", "message": "There is no story reply to correct yet. Use /fix to keep a fact."}
            return
        st = self.repo.get_state(conv_id)
        fact = aedo_desk.save_fact(st, text)
        self.repo.save_state(conv_id, st)
        self.repo.update_message_meta(user["id"], {"redo": fact})
        yield {"type": "rolled_back", "last_message_id": user["id"]}
        try:
            async with aclosing(self._reply(conv_id, self.repo.get_message(user["id"]))) as turn:
                async for event in turn:
                    yield event
        finally:
            self.repo.update_message_meta(user["id"], {}, drop=("redo",))  # one reply only; the fact stays

    async def regenerate(self, conv_id: int) -> AsyncIterator[dict]:
        try:
            self.repo.get(conv_id)
        except NotFound as exc:
            yield {"type": "error", "message": str(exc)}
            return
        lock = self._lock(conv_id)
        if lock.locked():
            yield {"type": "error", "message": "This conversation is still busy with the previous turn."}
            return
        async with lock:
            last = self.repo.last_message(conv_id)
            if last and last["meta"].get("app"):  # the app's own answer: written again by the app, never by the model
                self._rollback_message(conv_id, last)
                mine = self.repo.last_message(conv_id)
                answer = self._by_app(conv_id, (mine["meta"] or {}).get("command", ""))
                if answer:
                    self._rollback_message(conv_id, mine)
                    for event in answer:
                        yield event
                    return
                last = mine
            if last and last["role"] == "assistant":
                if last["meta"].get("opening"):
                    yield {"type": "error", "message": "The opening scene cannot be regenerated."}
                    return
                fixed = self._scene_fixed(conv_id)
                self._rollback_message(conv_id, last)
                self._scene_reapply(conv_id, fixed)
                last = self.repo.last_message(conv_id)
            if not last or last["role"] != "user":
                yield {"type": "error", "message": "There is nothing to regenerate yet."}
                return
            yield {"type": "rolled_back", "last_message_id": last["id"]}
            async with aclosing(self._reply(conv_id, last)) as turn:
                async for event in turn:
                    yield event

    async def continue_reply(self, conv_id: int) -> AsyncIterator[dict]:
        """Keep writing the last reply from where it stopped (the new text is added to the same message)."""
        try:
            self.repo.get(conv_id)
        except NotFound as exc:
            yield {"type": "error", "message": str(exc)}
            return
        lock = self._lock(conv_id)
        if lock.locked():
            yield {"type": "error", "message": "This conversation is still busy with the previous turn."}
            return
        async with lock:
            last = self.repo.last_message(conv_id)
            if not last or last["role"] != "assistant" or last["meta"].get("opening"):
                yield {"type": "error", "message": "Only the last reply can be continued."}
                return
            settings = self.settings.all()
            npcs = self.repo.list_npcs(conv_id)
            messages = await self._story_prompt(conv_id, settings)
            messages.append({"role": "user", "content": CONTINUE_PROMPT})
            yield {"type": "continue_start", "message_id": last["id"]}
            partial: list[str] = []
            error: str | None = None
            try:
                player = self.repo.get_state(conv_id)["player"].get("name") or ""
                async with aclosing(self.llm.stream_chat(messages, stop=stop_words(player), max_tokens=reply_token_limit(settings),
                                                         story=True)) as pieces:
                    async for piece in pieces:
                        partial.append(piece)
                        yield {"type": "token", "text": piece}
            except LLMError as exc:
                error = str(exc)
            # Keep whatever was written, even after an error or Stop (finally runs when the stream is closed).
            finally:
                added = trim_incomplete("".join(partial)) if error is None else "".join(partial).strip()
                added = HALF_TAG.sub("", added).strip()
                if added:
                    joined = last["content"].rstrip() + ("\n\n" if added[:1].isupper() or added[:1] in "\"*[" else " ") + added
                    # cut from the whole reply: a Continue that is only your own line disappears too
                    joined = canon.cut_player_speech(canon.cut_notes(joined), player)
                    text, extra, met = process_reply(joined, npcs,
                                                     by_speaker=self.repo.get(conv_id)["scenario"].get("mode") != "character")
                    for npc_id in met:
                        self.repo.update_npc(npc_id, met=True)
                    more: dict = {}
                    scenario = self.repo.get(conv_id)["scenario"]
                    fight_rules = self._fight_rules(scenario)
                    if fight_rules or combat.active(scenario, self.repo.get_state(conv_id)):  # Continue can open or close a fight too
                        text, *marks = fights.take_tags(text)
                        if marks[0] or marks[1]:
                            lines = self._apply_fight_marks(conv_id, scenario, fight_rules, marks)
                            if lines:
                                more["fight_lines"] = (last["meta"].get("fight_lines") or []) + lines
                    text, got = loot.take_tags(text)
                    bag = self._apply_loot(conv_id, scenario, got)
                    if bag:
                        more["changes"] = (last["meta"].get("changes") or []) + bag
                    if self._arsenal_on(conv_id):  # and call out a technique
                        text, found = arsenal.take_from_reply(text, npcs, self.repo.get_state(conv_id)["player"].get("name") or "")
                        kept = self._keep_moves(conv_id, npcs, found) if found else []
                        if kept:
                            more["moves"] = (last["meta"].get("moves") or []) + kept
                    self.repo.update_message(last["id"], text)
                    self.repo.update_message_meta(last["id"], {**extra, **more, **self._under_reply(text, scenario, npcs, conv_id),
                                                               "continued": True})
                    self._scene_after(conv_id, "", added)
            if error:
                yield {"type": "error", "message": error}
                return
            if not added:
                yield {"type": "error", "message": "The model had nothing to add."}
                return
            yield {"type": "message_updated", "message": self.repo.get_message(last["id"])}
            if self._scene_on(conv_id):
                yield {"type": "state", "state": self.repo.get_state(conv_id), "npcs": self.repo.list_npcs(conv_id), "changes": []}
            yield {"type": "done"}

    # ------------------------------------------------------- editing history
    async def _story_prompt(self, conv_id: int, settings: dict, extra_user: str | None = None) -> list[dict]:
        """The story's prompt as it stands (no memory search), used by Continue and by the warm-up."""
        conv = self.repo.get(conv_id)
        scenario = conv["scenario"]
        state = self.repo.get_state(conv_id)
        npcs = self.repo.list_npcs(conv_id)
        history = aedo_desk.without_ooc(self.repo.list_messages(conv_id, after_id=conv["summary_upto"]))
        if extra_user is not None:
            history = [*history, {"role": "user", "content": extra_user, "meta": {}}]
        recent = [m["content"] for m in reversed(history)]
        card = cardextras.for_sheet(compiled_card(scenario), state, npcs)  # short description, lore for this sheet
        lore = select_entries(card.get("lorebook"), recent, int(int(settings["context_window"]) * 0.1))
        said = next((m["content"] for m in reversed(history) if m["role"] == "assistant"), "")[-300:]
        typed = [m["content"] for m in history if m["role"] == "user"]
        asked = strip_thoughts(typed[-2] if extra_user is not None and len(typed) > 1 else typed[-1] if typed and extra_user is None else "")
        rules, house, rules_now = await self._rules_for(scenario, said, settings,
                                                        fighting=bool((state.get("fight") or {}).get("active")),
                                                        held=combat.held_rules(scenario, state), trigger=asked)
        tpl = self._status_template(scenario, settings)
        messages, _debug = self.prompts.build(
            scenario=card, state=state, npcs=npcs, summary=conv["summary"], memories=[],
            skills=self.skills.attached((scenario.get("skills") or {}).get("attached", [])),
            history=history if tpl else with_latest_status(history), settings=settings,
            app_status=statusbook.render(tpl, state, npcs) if tpl else None, pinned=conv.get("pinned_memory", ""),
            player_lore=conv.get("player_lore"), lore=lore, player_name=state["player"].get("name") or "", house_rules=house,
            rules=rules, rules_now=rules_now, fight_rules=self._fight_rules(scenario),
            fight_now=combat.prompt_text(scenario, state, npcs),
            present=self._scene_people(conv_id, self._present(conv_id, state), npcs) if self._scene_on(conv_id) else None,
            status_due=None if tpl else self._status_due(conv_id, scenario),
            cantos=self.cantos.prompt_section(conv_id, int(settings["context_window"]) * 3 // 10) if self.cantos else "",
        )
        return messages

    async def warm(self, conv_id: int) -> bool:
        """Read the story's prompt ahead of time (built-in engine only), while the player reads and types: the
        engine keeps it in the story's memory slot, so the next reply only reads the new message.
        Without this, the first reply after opening a game rereads everything (about a minute on an RX 580)."""
        settings = self.settings.all()
        if settings.get("ai_engine") != "builtin" or self.is_busy(conv_id):
            return False
        # No turn lock: if the player sends a message meanwhile, the engine finishes this first and reuses it.
        if self._warming.get(conv_id):
            return False
        self._warming[conv_id] = True
        try:
            messages = await self._story_prompt(conv_id, settings, extra_user="…")
            save_as = await self._restore_prefix(settings, messages)
            async with aclosing(self.llm.stream_chat(messages, max_tokens=1, story=True)) as pieces:
                async for _ in pieces:
                    pass
            if save_as:
                await self._save_prefix(save_as)
        except Exception as exc:  # only a head start: nothing is lost if it fails
            log.info("Warm-up skipped: %s", exc)
            return False
        finally:
            self._warming.pop(conv_id, None)
        return True

    async def _restore_prefix(self, settings: dict, messages: list[dict]) -> str | None:
        """A card's beginning saved on disk is loaded back instead of being read again (0.5 s instead of a minute).
        Returns the file to write after this warm-up, when there is none yet for this beginning."""
        if not settings.get("engine_keep_prefix", True) or self.runtime is None or not messages or not hasattr(self.llm, "slot"):
            return None
        fixed = messages[0]["content"].split("## Story so far")[0]  # the summary changes; the card does not
        key = hashlib.sha1((str(settings.get("engine_model_path")) + str(settings.get("context_window")) + fixed)
                           .encode("utf-8")).hexdigest()[:16]
        name = f"{key}.bin"
        path = runtime.SLOT_DIR / name
        fresh = self._prefix != (self.runtime.generation, key)
        self._prefix = (self.runtime.generation, key)
        if path.exists() and fresh:
            if await self.llm.slot("restore", name):
                path.touch()
            else:
                path.unlink(missing_ok=True)  # made by another engine setup: written again below
        # written once per game and engine start: a few hundred MB, so not at every small change of the beginning
        owner = (self.runtime.generation, messages[0]["content"][:600])
        if path.exists() or owner in self._saved_prefixes:
            return None
        self._saved_prefixes.add(owner)
        return name

    async def _save_prefix(self, name: str) -> None:
        if await self.llm.slot("save", name):  # a few hundred MB each: only the newest few are kept
            files = sorted(runtime.SLOT_DIR.glob("*.bin"), key=lambda p: p.stat().st_mtime, reverse=True)
            for old in files[KEPT_PREFIXES:]:
                old.unlink(missing_ok=True)

    async def _sheet_from_text(self, conv_id: int, text: str, tpl: str | None) -> tuple[dict, list[str]]:
        """Read a character sheet written in the chat into the Sheet tab and the card's status block."""
        st = self.repo.get_state(conv_id)
        fields = statusbook.custom_fields(tpl) if tpl else []
        opening = next((m["content"] for m in self.repo.list_messages(conv_id) if m["role"] == "assistant"), "")
        try:
            sheet = (sheetchat.parse_sheet(text, fields)  # "Field: value" lines need no model
                     or await sheetchat.read_sheet(self.llm, opening, text, fields, st.get("card_status")))
        except Exception as exc:  # the sheet stays as it was; the story goes on
            log.warning("Reading the sheet from the chat failed: %s", exc)
            return st, []
        if not sheet:
            return st, []
        st = self.repo.get_state(conv_id)
        got = sheetchat.apply_sheet(st, sheet, keep_existing=st.get("setup") != "card")
        if fields:
            got += statusbook.apply_changes(st, tpl, [x for x in sheet.get("status") or [] if isinstance(x, dict)])
        if got:
            st["sheet_from_chat"] = True
            cardstats.enforce(self.repo.get(conv_id)["scenario"], st)
            self.repo.save_state(conv_id, st)
        return st, got

    async def sheet_from_message(self, conv_id: int, message_id: int) -> dict:
        """"📋 Use as my sheet" on one of your messages: read it again into the Sheet tab and the status."""
        msg = self.repo.get_message(message_id)
        if not msg or msg["conversation_id"] != conv_id or msg["role"] != "user":
            raise ValueError("Only your own messages can be used as your sheet.")
        if self.is_busy(conv_id):
            raise ValueError("This conversation is still busy with the previous turn.")
        async with self._lock(conv_id):
            conv = self.repo.get(conv_id)
            tpl = self._status_template(conv["scenario"], self.settings.all())
            st, got = await self._sheet_from_text(conv_id, msg["content"], tpl)
        if not got:
            raise ValueError("No sheet details were found in that message.")
        return {"state": st, "npcs": self.repo.list_npcs(conv_id), "changes": ["Your sheet: " + "; ".join(got)]}

    def is_busy(self, conv_id: int) -> bool:
        return self._lock(conv_id).locked()

    def edit_message(self, message_id: int, content: str) -> dict:
        """Change the text of one message in place. Sheet, NPCs and memories are left as they are."""
        msg = self.repo.get_message(message_id)
        if self.is_busy(msg["conversation_id"]):
            raise BusyError("Wait for the current reply to finish before editing.")
        content = (content or "").strip()
        if not content:
            raise ValueError("A message cannot be empty.")
        self.repo.update_message(message_id, content)
        self.repo.update_message_meta(message_id, {"edited": True})
        return self.repo.get_message(message_id)

    def _truncate_after(self, conv_id: int, message_id: int, inclusive: bool) -> int:
        """Delete the messages after `message_id` (and itself if `inclusive`).

        Sheet and NPCs go back to how they were before the first removed reply, the
        memories created by removed messages are forgotten, and a summary that covered
        removed text is discarded (it is rebuilt automatically when the story gets long).
        """
        rows = self.repo.list_messages(conv_id, after_id=message_id - 1 if inclusive else message_id, with_snapshot=True)
        if not rows:
            return 0
        # The first saved state among the removed messages (a trade, power or rest saves one on the player's message).
        snap_msg = next((m for m in rows if m.get("snapshot")), None)
        if snap_msg:
            self.repo.restore_snapshot(conv_id, snap_msg["snapshot"])
        for m in rows:
            self.memory.delete_by_message(m["id"])
            if m is rows[0] and self.cantos:
                self.cantos.trim(conv_id, m["id"])
            self.repo.delete_message(m["id"])
        conv = self.repo.get(conv_id)
        if conv["summary"] and conv["summary_upto"] >= rows[0]["id"]:
            self.repo.set_summary(conv_id, "", 0)
        return len(rows)

    def fork(self, conv_id: int, message_id: int) -> int:
        """Save point: a new game that starts from this message. The original game is not changed."""
        if self.is_busy(conv_id):
            raise BusyError("Wait for the current reply to finish before making a save point.")
        return self.repo.fork(conv_id, message_id)

    def rewind(self, conv_id: int, message_id: int, inclusive: bool = False) -> dict:
        """Go back in the story: remove everything after a message (and the message too if `inclusive`)."""
        if self.is_busy(conv_id):
            raise BusyError("Wait for the current reply to finish before rewinding.")
        msg = self.repo.get_message(message_id)
        if msg["conversation_id"] != conv_id:
            raise NotFound(f"Message {message_id} not found")
        if inclusive and msg["meta"].get("opening"):
            raise ValueError("The opening scene cannot be deleted. Rewind to it instead.")
        return {"removed": self._truncate_after(conv_id, message_id, inclusive)}

    async def resend(self, conv_id: int, message_id: int, content: str) -> AsyncIterator[dict]:
        """Edit one of the player's messages, discard everything after it and write a new reply."""
        lock = self._lock(conv_id)
        if lock.locked():
            yield {"type": "error", "message": "This conversation is still busy with the previous turn."}
            return
        async with lock:
            try:
                msg = self.repo.get_message(message_id)
            except NotFound as exc:
                yield {"type": "error", "message": str(exc)}
                return
            content = (content or "").strip()
            if msg["conversation_id"] != conv_id or msg["role"] != "user":
                yield {"type": "error", "message": "Only your own messages can be re-sent."}
                return
            if not content:
                yield {"type": "error", "message": "A message cannot be empty."}
                return
            scenario_now = self.repo.get(conv_id)["scenario"]
            answer = self._by_app(conv_id, content)
            if answer:  # a command the app answers by itself takes this message's place
                self._truncate_after(conv_id, message_id, inclusive=True)
                yield {"type": "rolled_back", "last_message_id": message_id}
                for event in answer:
                    yield event
                return
            hit = cardextras.command(scenario_now, content, (self.repo.get_state(conv_id).get("player") or {}).get("name", ""))
            if hit:
                content = hit[0]
                self.repo.update_message_meta(message_id, {"command": hit[1]})
            elif content != msg["content"]:
                self.repo.update_message_meta(message_id, {}, drop=("command",))
            snap = self.repo.get_message(message_id, with_snapshot=True).get("snapshot")
            # a fight action, trade, ability, rest or time skip: its dice and effects are undone
            if snap and any(msg["meta"].get(k) for k in PREPARE_KINDS + ("app_line",)):
                content = strip_app_line(content, msg["meta"])
                if not content:
                    yield {"type": "error", "message": "This message is only the app's result (dice, purchase, rest…). "
                                                       "Use Undo or Rewind and take the action again to roll fresh."}
                    return
            fixed = self._scene_fixed(conv_id)
            self._truncate_after(conv_id, message_id, inclusive=False)
            conv = self.repo.get(conv_id)
            if conv["summary"] and conv["summary_upto"] >= message_id:
                self.repo.set_summary(conv_id, "", 0)
            if snap:
                self.repo.restore_snapshot(conv_id, snap)
                self.repo.set_message_snapshot(message_id, None)
                self.repo.update_message_meta(message_id, {}, drop=PREPARE_KINDS + ("app_line",))
                try:  # new words that still skip time ("I sleep until dawn") move the clock again
                    prepare, own = self._time_skip(conv_id, content)
                except ValueError:
                    prepare = None
                if prepare is not None:
                    before = self.repo.capture_snapshot(conv_id)
                    new_state, line = prepare(self.repo.get_state(conv_id))
                    self.repo.save_state(conv_id, new_state)
                    content = f"{own}\n\n{line}".strip() if own else line
                    self.repo.set_message_snapshot(message_id, before)
                    self.repo.update_message_meta(message_id, {"time_skip": True, "app_line": line})
                yield {"type": "state", "state": self.repo.get_state(conv_id), "npcs": self.repo.list_npcs(conv_id), "changes": []}
            # the new words pay their own skills and keep their own techniques (the old ones were just undone)
            self.repo.update_message_meta(message_id, {}, drop=("skills_used", "moves"))
            own_words = not self.repo.get_message(message_id)["meta"].get("time_skip")
            marks, paid = self._player_marks(conv_id, content, None, skills=own_words)
            before = (marks or {}).pop("snapshot", None)
            if before:
                if not self.repo.get_message(message_id, with_snapshot=True).get("snapshot"):
                    self.repo.set_message_snapshot(message_id, before)
                self.repo.update_message_meta(message_id, marks)
            if paid:
                yield {"type": "state", "state": paid, "npcs": self.repo.list_npcs(conv_id), "changes": []}
            st_now = self.repo.get_state(conv_id)
            scenario = self.repo.get(conv_id)["scenario"]
            if combat.active(scenario, st_now):
                meta = self._combat_turn(conv_id, scenario, content, None)
                if meta:
                    before = meta.pop("snapshot")
                    if not self.repo.get_message(message_id, with_snapshot=True).get("snapshot"):
                        self.repo.set_message_snapshot(message_id, before)
                    if meta:
                        self.repo.update_message_meta(message_id, meta)
            elif (st_now.get("fight") or {}).get("active") and self._fight_rules(scenario):
                fights.count_turn(st_now, content)  # the new words are this fight's exchange (the snapshot undid the old one)
                self.repo.save_state(conv_id, st_now)
            self._scene_reapply(conv_id, fixed)
            self.repo.update_message_meta(message_id, {}, drop=("moved_from", "moved_to"))
            kept = self.repo.get_message(message_id)["meta"]  # a time skip just redone empties the scene
            meta, _ = self._scene_before(conv_id, content, {k: kept[k] for k in ("time_skip", "app_line") if k in kept})
            before = (meta or {}).pop("snapshot", None)
            if before:
                if not self.repo.get_message(message_id, with_snapshot=True).get("snapshot"):
                    self.repo.set_message_snapshot(message_id, before)
                self.repo.update_message_meta(message_id, meta)
            self.repo.update_message(message_id, content)
            self.repo.update_message_meta(message_id, {"edited": True})
            user_msg = self.repo.get_message(message_id)
            yield {"type": "rolled_back", "last_message_id": message_id}
            yield {"type": "user_updated", "message": user_msg}
            async with aclosing(self._reply(conv_id, user_msg)) as turn:
                async for event in turn:
                    yield event

    def undo(self, conv_id: int) -> dict:
        """Remove the last exchange (assistant reply + player message), restoring state and NPCs."""
        removed = 0
        last = self.repo.last_message(conv_id)
        if last and last["role"] == "assistant" and not last["meta"].get("opening"):
            self._rollback_message(conv_id, last)
            removed += 1
            last = self.repo.last_message(conv_id)
        if last and last["role"] == "user":
            if last.get("snapshot"):  # a fight action or a time skip changed the state before this message
                self.repo.restore_snapshot(conv_id, last["snapshot"])
            self.repo.delete_message(last["id"])
            self._forget_summary(conv_id, last["id"])
            if self.cantos:
                self.cantos.trim(conv_id, last["id"])
            removed += 1
        return {"removed": removed}

    # ---------------------------------------------------------------- internals
    def _rollback_message(self, conv_id: int, message: dict) -> None:
        snap = message.get("snapshot")
        if snap:
            self.repo.restore_snapshot(conv_id, snap)
        self.memory.delete_by_message(message["id"])
        if self.cantos:
            self.cantos.trim(conv_id, message["id"])
        self.repo.delete_message(message["id"])
        self._forget_summary(conv_id, message["id"])

    def _forget_summary(self, conv_id: int, removed_id: int) -> None:
        """A summary that told a message that no longer exists is dropped; the next fold rebuilds it from the rest."""
        if self.repo.get(conv_id)["summary_upto"] >= removed_id:
            self.repo.set_summary(conv_id, "", 0)

    def _auto_title(self, conv_id: int, text: str) -> None:
        conv = self.repo.get(conv_id)
        scenario_name = conv["scenario"].get("name", "")
        if conv["title"] in DEFAULT_TITLES or conv["title"] == scenario_name:
            said = strip_thoughts(text)  # thoughts and GM messages never end up in the title
            if said and not said.startswith(("\U0001F3B2", "\u2694", "\u2728", "\U0001F6D2", "\U0001F4B0", "\u23f3", "\U0001F6CC")):
                self.repo.rename(conv_id, truncate(f"{scenario_name}: {said}" if scenario_name else said, 60))

    def _apply_fight_marks(self, conv_id: int, scenario: dict, fight_rules: dict, marks) -> list[str]:
        """[[fight: …]] / [[fight end: …]] taken from a reply: start or close the fight, and pay its EXP."""
        st = self.repo.get_state(conv_id)
        lines: list[str] = []
        starts, ends = marks
        day = self._day(scenario, st)

        def begin():
            f = st.get("fight") or {}
            if starts and not f.get("active"):
                fights.start(st, *starts[-1])
                if fight_rules:
                    lines.append(f"⚔ {starts[-1][1].capitalize()} with {starts[-1][0]} begins")
            elif starts and f.pop("by_app", False):  # app/combat.py started it: the Aedo says what kind it is
                f["kind"] = starts[-1][1]

        def end():
            # app/combat.py: an end before the fewest exchanges is ignored
            if ends and (st.get("fight") or {}).get("active") and combat.may_end(scenario, st):
                if fight_rules:
                    lines.extend(fights.finish(fight_rules, st, ends[-1][0], ends[-1][1], day))
                else:
                    st["fight"] = {"active": False}

        # a fight going on ends before a new one starts; with none going on, one can start and end in one reply
        for step in ((end, begin) if (st.get("fight") or {}).get("active") else (begin, end)):
            step()
        self.repo.save_state(conv_id, st)
        return lines

    def _known_names(self, conv_id: int, scenario: dict, npcs: list[dict]) -> list[str]:
        """Words that are capitalized but are not a new person: people, places, days, months, pools and money."""
        st = self.repo.get_state(conv_id)
        cal = scenario.get("calendar") or {}
        return ([n["name"] for n in npcs] + [st["player"].get("name") or "", scenario.get("name") or "",
                scenario.get("currency") or ""] + list(st.get("resources") or {})
                + [x["name"] for x in st.get("locations", [])]
                + [name for p in scenario.get("places") or [] for name in [p["name"], *p.get("aliases", [])]]
                + list(cal.get("weekdays") or []) + [m["name"] for m in cal.get("months") or []])

    async def add_offered(self, conv_id: int, message_id: int, name: str) -> dict:
        """The "Add Mira?" button: the person joins the game and only now is their profile written."""
        msg = self.repo.get_message(message_id)
        offered = msg["meta"].get("new_names") or []
        if msg["conversation_id"] != conv_id or name not in offered:
            raise NotFound("That name is no longer offered.")
        if self.is_busy(conv_id):
            raise BusyError("Wait for the current reply to finish.")
        card = self.repo.get(conv_id)["scenario"]
        seen = " ".join(x for x in re.split(r"(?<=[.!?])\s+", msg["content"]) if re.search(rf"\b{re.escape(name)}\b", x))
        npc = self.repo.add_npc(conv_id, name, description=truncate(seen, 240))
        try:
            values = await npcfill.fill_one(self.llm, card, npc)
        except LLMError as exc:  # added anyway; the boxes can be written by hand
            log.warning("Could not write %s's profile: %s", name, exc)
            values = {}
        if values:
            full = npcfill.merge(npc, values)
            npc = self.repo.update_npc(npc["id"], personality=full.get("personality"), speech_style=full.get("speech_style"),
                                       appearance=full.get("appearance"))
        self.repo.update_message_meta(message_id, {"new_names": [n for n in offered if n != name]})
        return {"message": self.repo.get_message(message_id), "npcs": self.repo.list_npcs(conv_id)}

    def _apply_loot(self, conv_id: int, scenario: dict, got: dict) -> list[str]:
        """The reply's money and item tags, on cards that keep a bag (not on buy / pay turns: already counted)."""
        if not any(got.values()) or scenario.get("mode") == "character" or resolve_features(scenario)["tracker"] != "full":
            return []
        said = next((m["content"] for m in reversed(self.repo.recent_messages(conv_id, 4)) if m["role"] == "user"), "")
        if is_trade(said):
            return []
        state, lines = apply_state_updates(self.repo.get_state(conv_id), normalize_updates(got))
        self.repo.save_state(conv_id, state)
        return lines

    def _add_changes(self, message_id: int, lines: list[str]) -> None:
        """Lines shown under a reply, added to what is already there."""
        if lines:
            shown = self.repo.get_message(message_id)["meta"].get("changes") or []
            self.repo.update_message_meta(message_id, {"changes": shown + lines})

    def _keep_moves(self, conv_id: int, npcs: list[dict], found_moves: list) -> list:
        st = self.repo.get_state(conv_id)
        kept = arsenal.keep(st, found_moves, npcs)
        if kept:
            self.repo.save_state(conv_id, st)
        return kept

    def _under_reply(self, reply: str, scenario: dict, npcs: list[dict], conv_id: int) -> dict:
        """What is shown under a reply: roll and buy buttons, and warnings (family ties, day, amounts, hidden people)."""
        out: dict = {}
        asked = find_checks(reply)  # "Make a DEX (Stealth) check, DC 13" becomes a roll button
        if asked:
            out["checks"] = asked
        offers = find_offers(reply, scenario.get("currency") or "gold")  # "a lantern (5 gold)" becomes a buy button
        if offers:
            out["offers"] = offers
        claims = canon.invented_ties(reply, scenario.get("relations") or "", [n["name"] for n in npcs])
        if claims:  # a family tie the card's table does not back
            out["canon_warnings"] = claims
        st = self.repo.get_state(conv_id)
        cal = scenario.get("calendar") or {}
        day_known = bool(cal.get("enabled") and cal.get("months"))
        amounts = {name: p["current"] for name, p in (st.get("resources") or {}).items()}
        if scenario.get("mode") != "character" and resolve_features(scenario)["tracker"] == "full":  # the card keeps money
            amounts[scenario.get("currency") or "gold"] = st.get("gold", 0)
        wrong = guard.warnings(
            reply, today=cal["weekdays"][worldtime.now(cal, worldtime.clock_of(st))["weekday"]] if day_known else "",
            weekdays=cal.get("weekdays") if day_known else None, amounts=amounts,
            hidden=[n["name"] for n in self.repo.list_npcs(conv_id) if not n.get("active", True)],
            taken_out=(st.get("present") or {}).get("out") if self._scene_on(conv_id) else None,
            powers=self._owned_powers(st))
        if wrong:
            out["guard_warnings"] = wrong
        return out

    @staticmethod
    def _owned_powers(state: dict) -> list[str]:
        """What the player can cast: sheet abilities, their named techniques and what they carry. Empty without a sheet."""
        player = (state.get("player") or {}).get("name") or "Player"
        known = [a.get("name", "") for a in state.get("abilities") or []]
        known += [m.get("name", "") for m in (state.get("arsenal") or {}).get(player) or []]
        if not known:
            return []
        carried = state.get("inventory") or []
        return known + [str(i.get("name", "") if isinstance(i, dict) else i) for i in carried]

    def _settle_reply(self, conv_id: int, reply: str, scenario: dict, npcs: list[dict], player: str,
                      tpl: str | None) -> tuple[str, dict]:
        """What a reply goes through before it is saved, whether it finished or was stopped: the undo copy first,
        then who was met, the card's values, fight and technique tags, and what is shown under it."""
        snapshot = self.repo.capture_snapshot(conv_id)  # before anything below changes the game
        reply, extra, met = process_reply(reply, npcs, by_speaker=scenario.get("mode") != "character")
        for npc_id in met:
            self.repo.update_npc(npc_id, met=True)
        fight_rules = self._fight_rules(scenario)
        fight_marks: tuple = ([], [])
        measured = combat.active(scenario, self.repo.get_state(conv_id))
        if fight_rules or measured:  # [[fight: Nadia | spar]] … [[fight end: won | Body, INT]]: counted by the app, not shown
            reply, *fight_marks = fights.take_tags(reply)
        events = fight_rules.get("events") if fight_rules else None
        if events and (fight_marks[0] or fight_marks[1] or (self.repo.get_state(conv_id).get("fight") or {}).get("active")):
            st = self.repo.get_state(conv_id)
            st["fight_seen"] = True  # the fight pays its own EXP: the tracker adds none for these exchanges
            self.repo.save_state(conv_id, st)
        if tpl and extra.get("status"):  # the model wrote the block anyway: keep the card's values it reports
            st = self.repo.get_state(conv_id)
            skip: set = set()
            if fight_rules and ((st.get("fight") or {}).get("active") or fight_marks[0] or fight_marks[1]):
                # during a fight the app pays the EXP: the model's own numbers for those bars would count it twice
                skip = set(fight_rules["stats"]) | {v for v in fight_rules["log"].values() if v}
            if events:
                skip |= counted_bars(fight_rules, st)
            skip |= {s["field"] for s in levels.growing(scenario, st, fight_rules)}  # these move by steps only
            skip |= cardextras.code_fields(scenario)
            statusbook.harvest(st, tpl, extra.pop("status"), skip)
            cardstats.enforce(scenario, st)  # a zero the story only now wrote
            self.repo.save_state(conv_id, st)
        reply, got = loot.take_tags(reply)  # [[give: …]] [[gold: +5]]: money and items, done by the app
        bag_lines = self._apply_loot(conv_id, scenario, got)
        found_moves: list = []
        if self._arsenal_on(conv_id):  # [[move: Nadia | Crimson Fang]] becomes a call-out, and Nadia keeps the move
            reply, found_moves = arsenal.take_from_reply(reply, npcs, player)
        meta = {"snapshot": snapshot, **extra}
        if bag_lines:
            meta["changes"] = bag_lines
        if fight_marks[0] or fight_marks[1]:
            lines = self._apply_fight_marks(conv_id, scenario, fight_rules, fight_marks)
            if lines:
                meta["fight_lines"] = lines
        if found_moves:
            kept = self._keep_moves(conv_id, npcs, found_moves)
            if kept:
                meta["moves"] = kept
        under = self._under_reply(reply, scenario, npcs, conv_id)
        if scenario.get("mode") != "character":
            new = offer_names(reply, self._known_names(conv_id, scenario, npcs))
            if new:
                under["new_names"] = new
        return reply, {**meta, **under}

    async def _reply(self, conv_id: int, user_msg: dict) -> AsyncIterator[dict]:
        if is_gm_message(user_msg["content"]):  # "/question": the Aedo answers outside the story
            async with aclosing(self._aedo_answer(conv_id, user_msg)) as answer:
                async for event in answer:
                    yield event
            return
        t_start = time.perf_counter()
        settings = self.settings.all()
        conv = self.repo.get(conv_id)
        scenario = conv["scenario"]
        state = self.repo.get_state(conv_id)
        sheet_before = {"card_status": dict(state.get("card_status") or {})}  # to show what this turn unlocks
        state_before = self.repo.get_state(conv_id)  # a copy: what the player had when they acted
        npcs = self.repo.list_npcs(conv_id)
        history = aedo_desk.without_ooc(self.repo.list_messages(conv_id, after_id=conv["summary_upto"]))
        previous_assistant = next((m for m in reversed(history[:-1]) if m["role"] == "assistant"), None)
        previous_text = previous_assistant["content"] if previous_assistant else ""
        said = strip_thoughts(user_msg["content"])  # NPC-visible part of the player's message
        query = said + (" " + previous_text[-300:] if previous_text else "")
        # what this message changes is decided now, so the story tells the same thing the sheet will say
        decided, notes = ({}, []) if is_gm_message(user_msg["content"]) else cardextras.coming(
            scenario, state, said, self._told_lately(conv_id))
        here = None  # the scene director's list (None: off for this game)
        if self._scene_on(conv_id):
            here = self._scene_people(conv_id, self._present(conv_id, state), npcs, decided)
            active = list(dict.fromkeys([n["name"] for n in here] + scene_names(npcs, said)))
        else:
            active = scene_names(npcs, said, previous_text)
        memories = await self.memory.search(conv_id, query, active_names=active)
        skills = self.skills.attached((scenario.get("skills") or {}).get("attached", []))
        features = resolve_features(scenario, settings)
        hint = ""
        if features["appearance_hints"] and scenario.get("mode") != "character":
            hint = appearance_seed(self.rng, scenario.get("species") or [])

        recent = [m["content"] for m in reversed(history)]  # newest first, for the lorebook keyword scan
        card = cardextras.for_sheet(compiled_card(scenario), state, npcs)
        lore = select_entries(card.get("lorebook"), recent, int(int(settings["context_window"]) * 0.1))
        rules, house, rules_now = await self._rules_for(scenario, query, settings, fighting=bool((state.get("fight") or {}).get("active")),
                                                        held=combat.held_rules(scenario, state), trigger=said)
        tpl = self._status_template(scenario, settings)  # the card's INFO block, kept by the app
        messages, debug = self.prompts.build(
            scenario=card, state=state, npcs=npcs, summary=conv["summary"], memories=memories,
            skills=skills, history=history if tpl else with_latest_status(history), settings=settings,
            app_status=statusbook.render(tpl, state, npcs) if tpl else None, pinned=conv.get("pinned_memory", ""), player_lore=conv.get("player_lore"),
            appearance_hint=hint, lore=lore, status_due=None if tpl else self._status_due(conv_id, scenario),
            player_name=state["player"].get("name") or "", rules=rules, house_rules=house, rules_now=rules_now,
            cantos=self.cantos.prompt_section(conv_id, int(settings["context_window"]) * 3 // 10) if self.cantos else "",
            fight_rules=self._fight_rules(scenario), fight_now=combat.prompt_text(scenario, state, npcs), present=here,
        )
        yield {"type": "context", "debug": debug, "skills": [s["name"] for s in skills],
               "memories": [m["text"] for m in memories][: debug["memories"]], "rules": debug.get("rules", [])}

        player = state["player"].get("name") or ""
        stop = stop_words(player)
        if notes:
            messages = with_notes(messages, notes)
        if user_msg["meta"].get("time_skip"):  # after the time line itself: the last thing read
            for i in range(len(messages) - 2, -1, -1):  # and the story the model reads shows the old scene closed
                if messages[i]["role"] == "assistant":
                    messages = [*messages[:i], {**messages[i], "content": messages[i]["content"] + pacing.SCENE_BREAK}, *messages[i + 1:]]
                    break
            messages = [*messages[:-1], {**messages[-1], "content": messages[-1]["content"] + "\n\n" + pacing.NEW_SCENE}]

        partial: list[str] = []
        completed = False
        error: str | None = None
        t_first: float | None = None
        earlier = [m["content"] for m in history if m["role"] == "assistant"]
        try:
            for attempt in (1, 2):
                async with aclosing(self.llm.stream_chat(messages, stop=stop, max_tokens=reply_token_limit(settings),
                                                         story=True, progress=True)) as pieces:
                    async for piece in pieces:
                        if isinstance(piece, dict):  # still reading the prompt (how far it is), or waiting for a service's limit
                            yield {"type": "wait" if "wait" in piece else "progress", **piece}
                            continue
                        if t_first is None:
                            t_first = time.perf_counter()
                        partial.append(piece)
                        yield {"type": "token", "text": piece}
                        if "\n" in piece:  # app/pacing.py: a short message ends once somebody asks you something
                            written = "".join(partial)
                            end = pacing.asks_player(written, said, player)
                            if end:
                                partial[:] = [written[:end]]
                                break
                            if attempt == 1 and pacing.copying(written, earlier):
                                break
                written = "".join(partial)
                stale = pacing.copying(written, earlier) or pacing.cut_copied(written, earlier)[1]
                if attempt == 2 or (has_words(written) and not stale):
                    break
                log.warning("The reply %s: asking once more", "copied earlier ones" if stale else "had nothing in it")
                partial.clear()
                if stale:
                    messages = [*messages[:-1], {**messages[-1], "content": messages[-1]["content"] + "\n\n" + pacing.AGAIN}]
                yield {"type": "restart"}
            completed = True
        except LLMError as exc:
            error = str(exc)
        finally:
            if not completed:
                text = canon.cut_player_speech(canon.cut_notes(HALF_TAG.sub("", "".join(partial).strip())), player)
                if text:  # keep what was already written (error or the player pressed Stop)
                    text, meta = self._settle_reply(conv_id, text, scenario, npcs, player, tpl)
                    self.repo.add_message(conv_id, "assistant", text, {**meta, "interrupted": True})
                    self._scene_after(conv_id, user_msg["content"], text)
        if error:
            yield {"type": "error", "message": error}
            return
        t_end = time.perf_counter()

        # never speak for the player: a line the narrator wrote in their name is dropped (app/canon.py)
        reply = canon.cut_player_speech(trim_incomplete(canon.cut_notes("".join(partial))), player)
        reply = pacing.cut_copied(pacing.cut_player_thoughts(reply, player), earlier)[0]
        if tpl:  # the app keeps the sheet: one the model writes into the story is only noise it then repeats
            reply = pacing.drop_sheet_lines(reply, statusbook.custom_fields(tpl))
        reply = canon.fix_doubled_initials(reply, [player, *(n["name"] for n in npcs)])
        if not has_words(reply):
            yield {"type": "error", "message": "The model returned an empty reply. Try again or check the model."}
            return

        real_prompt = self._calibrate(messages)
        timing: dict = {}
        if settings.get("show_timing", True):
            written = estimate_tokens(reply)
            write_s = max(0.001, t_end - (t_first or t_end))
            timing = {
                "first_word_s": round((t_first or t_end) - t_start, 1),
                "write_s": round(write_s, 1),
                "tokens_per_s": round(written / write_s, 1),
                "prompt_tokens": real_prompt or debug["prompt_tokens"],
                "stable_tokens": debug["stable_tokens"],
                "volatile_tokens": debug["volatile_tokens"],
            }
        reply, meta = self._settle_reply(conv_id, reply, scenario, npcs, player, tpl)
        if timing:
            meta["timing"] = timing
        ended = story_ended(reply) and bool(scenario.get("ending") or scenario.get("length", "open") != "open")
        if ended:
            meta["finished"] = True
        assistant_msg = self.repo.add_message(conv_id, "assistant", reply, meta)
        st = self.repo.get_state(conv_id)
        moved = routes.advance(st, scenario.get("route"), (card.get("information") or {}).get("description") or "")  # next beat
        if ended:
            st["finished"] = True  # the card's ending happened: the chat offers the epilogue
        turned = [] if is_gm_message(user_msg["content"]) else self._turn_fields(scenario, st, reply,
                                                                                self._told_lately(conv_id), said, decided)
        if moved or ended or turned:
            self.repo.save_state(conv_id, st)
        yield {"type": "assistant_message", "message": self.repo.get_message(assistant_msg["id"])}

        tracker = features["tracker"]
        gone_to = user_msg["meta"].get("moved_to")  # the director moved the player before the prompt
        place_before = user_msg["meta"]["moved_from"] if gone_to else self.repo.get_state(conv_id).get("location", "")
        if not is_gm_message(user_msg["content"]):  # time, appointments, place and mood: done by code
            moved_on = self._move_world(conv_id, scenario, user_msg["content"], reply, assistant_msg["id"], gone_to)
            st = self.repo.get_state(conv_id)
            if self._turn_fields(scenario, st, before=self._told_lately(conv_id)):  # the clock may have just passed a field's last day
                self.repo.save_state(conv_id, st)
            now_here = self._scene_after(conv_id, user_msg["content"], reply)
            if now_here:
                moved_on = {"changes": [], "npcs": self.repo.list_npcs(conv_id), **(moved_on or {}), "state": now_here}
            if moved_on:
                yield {"type": "state", **moved_on}
        if is_gm_message(user_msg["content"]):
            pass  # a message to the GM, outside the story: nothing to track or remember
        elif tracker == "off":
            await self._remember_exchange(conv_id, user_msg["content"], reply, assistant_msg["id"])
        else:
            interval = features["tracker_interval"]
            skip_ok = bool(settings.get("tracker_skip", True))
            # app/codetrack.py: attitudes, promises and the memory of the exchange need no second call
            by_code = skip_ok and bool(settings.get("tracker_by_code", True))
            if by_code:
                found, answered = await self._track_by_code(conv_id, scenario, user_msg, reply, assistant_msg["id"], tracker, tpl)
                if found:
                    yield {"type": "state", **found}
            st = self.repo.get_state(conv_id)
            pending = int(st.get("untracked", 0)) + 1  # exchanges the tracker has not read yet, this one included
            _, exchanges = self._tracking_context(conv_id, min(pending, CATCH_UP) if skip_ok else interval)
            only = None  # the questions to ask (None = all)
            if by_code:
                pending, exchanges = 0, self._tracking_context(conv_id, 1)[1]
            if skip_ok:
                # fields the app keeps (stats that move by steps, fields with their own rule) do not call it
                kept = ({s["field"] for s in levels.growing(scenario, st, self._fight_rules(scenario))}
                        | cardextras.not_asked(scenario, st, exchanges))
                tpl_fields = [f for f in statusbook.custom_fields(tpl) if f not in kept] if tpl else []
                sheet = [x.get("key", "") for x in (scenario.get("systems") or {}).get("stats", [])]
                only = questions(exchanges, [n["name"] for n in npcs], list(st.get("resources") or {}), tpl_fields + sheet,
                                 player=(st.get("player") or {}).get("name", "") if by_code else None)
                growing = levels.growing(scenario, st, self._fight_rules(scenario))
                # a field whose word just showed up (a bond mark): worth asking even with no other sign
                if {r["field"] for r in scenario.get("field_rules") or [] if r.get("cues")} - kept:
                    only |= {"status_changes"}
                if growing and levels.mentioned(growing, exchanges, (st.get("player") or {}).get("name", "")):
                    only.add("stat_changes")
                if by_code:
                    only -= {"memories", "character_notes", "relationship_changes"} | answered
                    only -= self._never_used(scenario, st, tpl, tracker, user_msg["content"])
                    run = bool(only)
                else:
                    run = bool(only) or pending >= CATCH_UP
                    only |= {"memories", "character_notes"}
                    if pending >= CATCH_UP:
                        only.add("relationship_changes")
            else:
                run = self.repo.count_replies(conv_id) % interval == 0
            if not run or not exchanges:
                yield {"type": "state", **self._quiet_turn(conv_id, pending)}
            else:  # the tracker reads every exchange it has not seen yet
                yield {"type": "analysis_start"}
                t0 = time.perf_counter()
                result = await self._analyze(conv_id, scenario, exchanges, assistant_msg["id"], settings, tracker, only,
                                             remember=not by_code)
                timing["tracker_s"] = round(time.perf_counter() - t0, 1)
                if result is None:
                    if not by_code:
                        await self._remember_exchange(conv_id, user_msg["content"], reply, assistant_msg["id"])
                else:
                    yield {"type": "state", **result}

        st_now = self.repo.get_state(conv_id)
        sheet_fields = statusbook.custom_fields(tpl) if tpl else []
        if sheetchat.wanted(st_now, self.repo.count_replies(conv_id) + 1, user_msg["content"], sheet_fields):
            # your character sheet written in the chat fills the Sheet tab and the card's status (once)
            st_now, got = await self._sheet_from_text(conv_id, user_msg["content"], tpl)
            if got:
                yield {"type": "state", "state": st_now, "npcs": self.repo.list_npcs(conv_id), "changes": ["Your sheet: " + "; ".join(got)]}

        place_now = self.repo.get_state(conv_id).get("location", "")
        card_places = scenario.get("places") or []
        here = find_place(card_places, place_now) if place_now else None
        # a new place of the card (not just new words for the same one, "Grand Hall" -> "Grand Hall, by the fire")
        arrived = here and (here is not find_place(card_places, place_before) or not self.repo.has_meta(conv_id, "scene_picture"))
        fixed = place_picture(here) if arrived else None
        if fixed and not is_gm_message(user_msg["content"]):  # a place the card has a picture for: shown at once
            self.repo.update_message_meta(assistant_msg["id"], {"scene_picture": fixed})
            if self.cantos and settings.get("auto_keep_pictures", True):
                kept = self.cantos.auto_keep(conv_id, assistant_msg["id"], fixed, self.repo.get_state(conv_id))
                if kept:
                    self.repo.update_message_meta(assistant_msg["id"], {"kept_picture": kept["id"]})
            yield {"type": "scene_picture", "message_id": assistant_msg["id"], "picture": fixed}
            yield {"type": "message_updated", "message": self.repo.get_message(assistant_msg["id"])}
        elif settings.get("scene_pictures") and not is_gm_message(user_msg["content"]):
            first = not self.repo.has_meta(conv_id, "scene_picture")
            new_scene = first or (place_now and place_now != place_before)
            if new_scene:
                pic = await self._scene_picture(conv_id, assistant_msg["id"], reply, settings)
                if pic:
                    if self.cantos and settings.get("auto_keep_pictures", True):  # the first picture of each place goes in the map bag
                        kept = self.cantos.auto_keep(conv_id, assistant_msg["id"], pic, self.repo.get_state(conv_id))
                        if kept:
                            self.repo.update_message_meta(assistant_msg["id"], {"kept_picture": kept["id"]})
                    yield {"type": "scene_picture", "message_id": assistant_msg["id"], "picture": pic}
                    yield {"type": "message_updated", "message": self.repo.get_message(assistant_msg["id"])}

        if not is_gm_message(user_msg["content"]) and not ended:
            reached = await self._card_ending(conv_id, scenario)
            if reached:
                self.repo.update_message_meta(assistant_msg["id"], {"ending": reached})
                yield {"type": "message_updated", "message": self.repo.get_message(assistant_msg["id"])}

        opened = (levels.reach_lines(scenario, state_before, user_msg["content"])  # decided before the reply
                  + levels.unlocked(scenario, sheet_before, self.repo.get_state(conv_id)))  # a level reached this turn
        if opened:
            self._add_changes(assistant_msg["id"], opened)
            yield {"type": "state", "state": self.repo.get_state(conv_id), "npcs": self.repo.list_npcs(conv_id), "changes": opened}
            yield {"type": "message_updated", "message": self.repo.get_message(assistant_msg["id"])}

        if tpl:  # the status block for this reply, filled by the app after the tracker ran
            block = statusbook.render(tpl, self.repo.get_state(conv_id), self.repo.list_npcs(conv_id))
            self.repo.update_message_meta(assistant_msg["id"], {"status": block})
            yield {"type": "message_updated", "message": self.repo.get_message(assistant_msg["id"])}

        if len(self.repo.list_npcs(conv_id)) > len(npcs):  # a newcomer the tracker just added may already be acting
            newcomer = self._scene_after(conv_id, user_msg["content"], reply)
            if newcomer:
                yield {"type": "state", "state": newcomer, "npcs": self.repo.list_npcs(conv_id), "changes": []}
        if settings["auto_summary"]:
            # Folding old rounds into the summary runs after the reply, in the background: you can read and send
            # meanwhile (it waits for its turn on the engine like any helper call).
            if conv_id not in self._summarizing:
                self._summarizing.add(conv_id)  # now, not when the task starts: _warm_later must see it
                self._background(self._summarize_then_warm(conv_id, settings, debug.get("history_room")))
        if settings.get("show_timing", True):
            timing["total_s"] = round(time.perf_counter() - t_start, 1)
            self.repo.update_message_meta(assistant_msg["id"], {"timing": timing})
            yield {"type": "timing", "timing": timing}
        yield {"type": "done"}

    async def _scene_picture(self, conv_id: int, message_id: int, text: str, settings: dict,
                             reroll_of: dict | None = None, kind: str = "place") -> dict | None:
        """Write a picture prompt for this scene and attach the picture link to the message (Pollinations paints it
        when the interface first shows it). A reroll keeps the prompt and changes only the seed."""
        try:
            if reroll_of and reroll_of.get("prompt"):
                prompt = reroll_of["prompt"]
            else:
                npcs = self.repo.list_npcs(conv_id)
                names = [n["name"] for n in npcs]
                state = self.repo.get_state(conv_id)
                player = state["player"].get("name") or ""
                names.append(player)
                shown = set(canon.people_in(text, [n["name"] for n in npcs]))
                people = [(n["name"], appearance_line(n.get("appearance") or {}) or truncate(n.get("description") or "", 160))
                          for n in npcs if n["name"] in shown]
                if player:  # the player's character, when the scene shows them (by name or as "you")
                    people.append((player, truncate(state["player"].get("description") or "", 200)))
                prompt = await write_prompt(self.llm, text, state, settings.get("scene_picture_style", ""), names,
                                            kind=kind, people=people[:5])
        except (LLMError, ValueError) as exc:
            log.warning("Scene picture prompt failed: %s", exc)
            return None
        seed = new_seed()
        use_pixai = settings.get("picture_service") == "pixai" and settings.get("pixai_api_key")
        pic = {"prompt": prompt, "seed": seed, "url": (pixai_url if use_pixai else picture_url)(prompt, seed)}
        self.repo.update_message_meta(message_id, {"scene_picture": pic})
        return pic

    async def paint_scene(self, conv_id: int, message_id: int, reroll: bool = False) -> dict:
        """The 🖼 button: paint the scene of a reply (or another version of its picture)."""
        msg = self.repo.get_message(message_id)
        if msg["conversation_id"] != conv_id or msg["role"] != "assistant":
            raise NotFound("Only the GM's replies can be painted.")
        if self.is_busy(conv_id):
            raise BusyError("Wait for the current reply to finish.")
        pic = await self._scene_picture(conv_id, message_id, msg["content"], self.settings.all(),
                                        msg["meta"].get("scene_picture") if reroll else None, kind="scene")
        if not pic:
            raise LLMError("The model could not describe this scene. Is the AI engine running?")
        return self.repo.get_message(message_id)

    async def _rules_for(self, scenario: dict, query: str, settings: dict, fighting: bool = False,
                         held: set = frozenset(), trigger: str | None = None) -> tuple[list[dict], list, list]:
        """Rulebook passages that fit this turn, the core rules that always apply, and those that apply this turn.
        `trigger`: the words that wake a rule set (the player's own message: a word in the narration, like "battlefield"
        or "power", is not a fight). A fight that is on counts through `fighting`."""
        if not self.rulebooks or not scenario.get("rulebooks"):
            return [], [], []
        ids = self.rulebooks.ready_ids(scenario["rulebooks"])
        if not ids:
            return [], [], []
        passages = await self.rulebooks.passages_for_turn(ids, query, int(settings.get("rules_char_budget", 1400)))
        always, now_ = self.rulebooks.core_rules(ids, query if trigger is None else trigger, fighting=bool(fighting))
        if resolve_features(scenario).get("rules_in_play") == "off":
            now_ = []  # the card turned off the text of the situational rule sets; their Fight EXP counting stays on
        if held:  # app/combat.py applies these rule sets itself: their text is not sent
            passages = [p for p in passages if str(p.get("book", "")).lower() not in held]
            always = [r for r in always if r[0].lower() not in held]
            now_ = [r for r in now_ if r[0].lower() not in held]
        return passages, always, now_  # now_: rule sets that apply this turn only (fights, trigger words)

    def _calibrate(self, messages: list[dict]) -> int | None:
        """Learn how many characters make one token for the model in use, from the real count the server reports,
        so the history is trimmed exactly instead of with a rough guess. Returns the real prompt size."""
        usage = getattr(self.llm, "last_usage", None) or {}
        real = int(usage.get("prompt_tokens") or 0)
        if real <= 50:
            return None
        chars = sum(len(m.get("content") or "") for m in messages)
        measured = chars / max(1, real - 6 * len(messages))  # ~6 tokens of chat template per message
        old = float(self.settings.get("chars_per_token"))
        new = round(max(2.5, min(5.0, old * 0.6 + measured * 0.4)), 3)
        if abs(new - old) >= 0.01:
            self.settings.update({"chars_per_token": new})
            set_chars_per_token(new)
        return real

    @staticmethod
    def _status_template(scenario: dict, settings: dict) -> str | None:
        """The card's INFO template when the app writes the block (the default), else None."""
        if resolve_features(scenario, settings).get("status_by", "app") != "app":
            return None
        return statusbook.template_of(scenario)

    def _status_due(self, conv_id: int, scenario: dict) -> bool | None:
        """None when the card has no status block; otherwise whether this reply should write one."""
        info = scenario.get("information") or {}
        every = int(info.get("status_every") or 0)
        if not every or not split_template(info.get("post_history") or "")[1]:
            return None
        return (self.repo.count_replies(conv_id) + 1) % every == 0

    def _tracking_context(self, conv_id: int, interval: int) -> tuple[int, list[tuple[str, str]]]:
        """(number of finished replies so far, the last `interval` exchanges as (player text, reply) pairs)."""
        count = self.repo.count_replies(conv_id)
        recent = self.repo.recent_messages(conv_id, interval * 2 + 8)  # only the last exchanges are read
        msgs = [m for m in recent if not m["meta"].get("opening") and not m["meta"].get("interrupted")]
        pairs: list[tuple[str, str]] = []
        i = len(msgs) - 1
        while i >= 1 and len(pairs) < interval:
            if msgs[i]["role"] == "assistant" and msgs[i - 1]["role"] == "user":
                if not is_gm_message(msgs[i - 1]["content"]):  # the tracker never reads thoughts or GM messages
                    pairs.append((strip_thoughts(msgs[i - 1]["content"]), msgs[i]["content"]))
                i -= 2
            else:
                i -= 1
        pairs.reverse()
        return count, pairs

    def _quiet_turn(self, conv_id: int, pending: int) -> dict:
        """No tracker this turn: it reads this exchange later."""
        st = self.repo.get_state(conv_id)
        st["untracked"] = pending
        self.repo.save_state(conv_id, st)
        return {"state": st, "npcs": self.repo.list_npcs(conv_id), "changes": []}

    def _move_world(self, conv_id: int, scenario: dict, user_text: str, reply: str, message_id: int,
                    gone_to: str | None = None) -> dict | None:
        """What code keeps after every reply: the clock and appointments (cards with a calendar), the player's new
        place (cards with places) and the scene's mood. None when nothing changed."""
        st = self.repo.get_state(conv_id)
        before = json.dumps(st, sort_keys=True)
        changes: list[str] = [f"Location: {gone_to}"] if gone_to else []
        here = destination(scenario.get("places") or [], user_text) or destination(scenario.get("places") or [], reply, NARRATED)
        if here and here != st.get("location"):
            st["location"] = here
            changes.append(f"Location: {here}")
        cal = scenario.get("calendar") or {}
        if cal.get("enabled") and cal.get("months"):
            skipped = user_text.startswith(("\u23f3", "\U0001F6CC"))  # a wait or a rest already moved the clock
            said = "" if skipped else user_text
            changes += self._move_clock(st, cal, {
                "minutes_passed": 0 if skipped else exchange_minutes(user_text, reply),
                "appointments": worldtime.appointments_in(cal, said, reply, worldtime.clock_of(st))})
        mood = scene_mood(reply, bool((st.get("fight") or {}).get("active")))
        if mood:
            st["scene_mood"] = mood
        if json.dumps(st, sort_keys=True) == before and not changes:
            return None
        self.repo.save_state(conv_id, st)
        self._add_changes(message_id, changes)
        return {"state": st, "npcs": self.repo.list_npcs(conv_id), "changes": changes}

    @staticmethod
    def _move_clock(state: dict, cal: dict, updates: dict) -> list[str]:
        """Move the clock (at most 12 hours a turn); appointments get their exact day."""
        changes = []
        before = worldtime.clock_of(state)
        for ap in updates.get("appointments", []):  # "tomorrow" counts from when it was said, before the clock moves
            ev = worldtime.add_event(state, cal, ap["text"], ap.get("when", ""), ap.get("days_from_now"))
            if ev:
                changes.append("Appointment: " + worldtime.describe_event(cal, ev, worldtime.day_index(cal, before)))
        weather = state.get("weather")
        worldtime.advance(state, cal, min(updates.get("minutes_passed", 0), worldtime.MAX_TURN_MINUTES))
        after = worldtime.clock_of(state)
        state["date_label"] = worldtime.format_now(cal, after)
        if worldtime.day_index(cal, after) != worldtime.day_index(cal, before):
            changes.append("New day: " + worldtime.format_date(cal, worldtime.now(cal, after)))
            back = resources.regenerate(state, "day", worldtime.day_index(cal, after) - worldtime.day_index(cal, before))
            if back:
                changes.append("Recovered: " + ", ".join(back))
        if state.get("weather") and state.get("weather") != weather:
            changes.append(f"Weather: {state['weather']}")
        return changes

    def _told_lately(self, conv_id: int) -> str:
        """The story's last few replies."""
        replies = [m["content"] for m in self.repo.list_messages(conv_id) if m["role"] == "assistant"]
        return "\n".join(replies[-6:])

    @staticmethod
    def _turn_fields(scenario: dict, state: dict, reply: str = "", before: str = "", said: str = "",
                     decided: dict | None = None) -> list[str]:
        """The sheet fields the app changes by itself (cardextras.turn_fields), with what comes with them."""
        changed = cardextras.turn_fields(scenario, state, reply, before, said, decided)
        if changed:
            cardstats.enforce(scenario, state)
            log.info("Changed by the app: %s", "; ".join(changed))
        return changed

    def _app_answer(self, conv_id: int, command: dict, typed: str):
        scenario, state = self.repo.get(conv_id)["scenario"], self.repo.get_state(conv_id)
        npcs = self.repo.list_npcs(conv_id)
        sheet = state.get("card_status") or {}
        stats = cardstats.normalize(scenario.get("card_stats"))
        levels_now = []
        for stat in stats.get("stats", []):
            if sheet.get(stat["name"]):
                _, level = levels.level_of(stat, sheet[stat["name"]])
                if level:
                    levels_now.append(f"- {stat['name']} {sheet[stat['name']]}: {level['name']}")
        near = [f"- {n['name']}: {n['relationship']:+d} ({relationship_label(n['relationship'])})"
                for n in npcs if n.get("met") and n.get("active", True)]
        filled = {
            "sheet": "\n".join(f"- {k}: {v}" for k, v in sheet.items()) or "- (empty)",
            "levels": "\n".join(levels_now) or "- (none)",
            "relationships": "\n".join(near) or "- nobody yet",
            "date": state.get("date_label") or state.get("time") or "not set",
            "commands": "\n".join(f"- {c['name']}: {c['description']}" for c in cardextras.normalize_commands(scenario.get("commands"))),
        }
        mine = self.repo.add_message(conv_id, "user", "/" + typed.lstrip("/"), {"command": typed})
        yield {"type": "user_message", "message": self.repo.get_message(mine["id"])}
        reply = self.repo.add_message(conv_id, "assistant", cardextras.answer_text(scenario, state, command, filled),
                                      {"ooc": True, "app": True})
        yield {"type": "assistant_message", "message": self.repo.get_message(reply["id"])}
        yield {"type": "done"}

    def places_now(self, conv_id: int) -> list[dict]:
        """The card's places the player knows: {name, here, who} (who the card's schedules put there now)."""
        scenario, state = self.repo.get(conv_id)["scenario"], self.repo.get_state(conv_id)
        places = scenario.get("places") or []
        told = [m["content"] for m in self.repo.list_messages(conv_id) if not m["meta"].get("app") and not m["meta"].get("command")]
        here = find_place(places, state.get("location", ""))
        npcs, card_npcs = self.repo.list_npcs(conv_id), scenario.get("npcs") or []
        return [{"name": p["name"], "here": bool(here and here["name"] == p["name"]),
                 "who": scene.scheduled(card_npcs, npcs, places, p["name"], scenario.get("calendar") or {}, state)}
                for p in known(places, told, state.get("location", ""))]

    def _by_app(self, conv_id: int, text: str):
        """The events answering a "/" command without the model (not run yet), or None when the model should answer."""
        scenario = self.repo.get(conv_id)["scenario"]
        if (text or "").strip().lower() == "/places" and scenario.get("places"):
            return self._places_answer(conv_id)
        own = cardextras.answered(scenario, text)
        return self._app_answer(conv_id, *own) if own else None

    def _places_answer(self, conv_id: int):
        scenario = self.repo.get(conv_id)["scenario"]
        pt = (scenario.get("language") or self.settings.all().get("response_language", "en")) == "pt-BR"
        lines = ["**Lugares**" if pt else "**Places**"]
        for p in self.places_now(conv_id):
            line = f"- {p['name']}"
            if p["here"]:
                line += " ← você está aqui" if pt else " ← you are here"
            if p["who"]:
                line += (" (rotina agora: " if pt else " (scheduled now: ") + ", ".join(p["who"]) + ")"
            lines.append(line)
        mine = self.repo.add_message(conv_id, "user", "/places", {"command": "/places"})
        yield {"type": "user_message", "message": self.repo.get_message(mine["id"])}
        reply = self.repo.add_message(conv_id, "assistant", "\n".join(lines), {"ooc": True, "app": True})
        yield {"type": "assistant_message", "message": self.repo.get_message(reply["id"])}
        yield {"type": "done"}

    async def _card_ending(self, conv_id: int, scenario: dict) -> dict | None:
        """One of the card's endings: code decides which can be asked about (app/cardextras.py), the model only
        whether each of those has happened."""
        if not scenario.get("endings") or self.repo.has_meta(conv_id, "ending"):
            return None
        history = aedo_desk.without_ooc(self.repo.list_messages(conv_id))
        state = self.repo.get_state(conv_id)
        story = cardextras.story_text(self.repo.get(conv_id)["summary"], history[-8:])
        player = (state.get("player") or {}).get("name", "")
        for ending in cardextras.eligible(scenario, state, sum(1 for m in history if m["role"] == "user"),
                                          self.repo.list_npcs(conv_id), story):
            try:
                answer = await self.llm.chat(cardextras.judge_messages(ending, player, story),
                                             json_schema=cardextras.JUDGE_SCHEMA, temperature=0.1, max_tokens=120)
            except LLMError as exc:
                log.warning("Ending check failed: %s", exc)
                return None
            if cardextras.judged(answer, story):
                return {"name": ending["name"], "rarity": ending["rarity"], "picture": ending["picture"],
                        "epilogue": ending["epilogue"].replace("{{user}}", player or "you")}
        return None

    async def _remember_exchange(self, conv_id: int, user_text: str, reply: str, message_id: int) -> None:
        text = f"Player: {truncate(strip_thoughts(user_text), 200)} | Response: {truncate(reply, 300)}"
        await self.memory.add(conv_id, text, kind="exchange", importance=2, message_id=message_id)

    def _apply_relationships(self, conv_id: int, state: dict, found: list[dict], mode: str, settings: dict) -> list[str]:
        """Attitude changes, counted by the app's table and capped; saves the reputation log. Returns the lines."""
        changes: list[str] = []
        max_step = int(settings["relationship_max_step"])
        main = next((n for n in self.repo.list_npcs(conv_id) if n["is_main"]), None)
        rep_log = state.setdefault("rep_log", [])
        for rc in found:
            npc = self.repo.find_npc(conv_id, rc["npc"])
            if mode == "character" and main:
                npc = main
            if not npc:
                continue
            if rc.get("event"):  # the model named what happened; the app's table says how much it counts
                delta = reputation.delta_for(rc["event"], npc["name"], rep_log)
            else:                # a number (a model that ignored the event list): capped below like any change
                delta = int(rc["delta"])
            delta = int(clamp(delta, -max_step, max_step))
            value = int(clamp(npc["relationship"] + delta, -100, 100))
            if value != npc["relationship"]:
                self.repo.update_npc(npc["id"], relationship=value)
                reputation.remember(state, npc["name"], rc.get("event", ""), value - npc["relationship"], rc["reason"])
                what = reputation.event_label(rc["event"]) if rc.get("event") else ""
                why = f" ({what}: {rc['reason']})" if what and rc["reason"] else f" ({what or rc['reason']})" if (what or rc["reason"]) else ""
                before, after = reputation.level(npc["relationship"])[0], reputation.level(value)[0]
                now = f", now {after}" if after != before else ""
                changes.append(f"{npc['name']}: relationship {value - npc['relationship']:+d} \u2192 {value}{why}{now}")
        if found:
            self.repo.save_state(conv_id, state)  # the reputation log (repeats count less)
        return changes

    def _never_used(self, scenario: dict, state: dict, tpl: str | None, tracker: str, user_text: str) -> set:
        """Questions whose answer _analyze would throw away for this game: never worth a call."""
        out: set = set()
        if tracker != "full" or scenario.get("mode") == "character":
            out |= {"hp_change", "quests", "new_locations"}
        cal = scenario.get("calendar") or {}
        if cal.get("enabled") and cal.get("months"):
            out.add("time")
            if cal.get("climate", "temperate") != "none":
                out.add("weather")
        if destination(scenario.get("places") or [], user_text):  # the player named a card place: code moved them
            out.add("location")
        if not (tpl and statusbook.custom_fields(tpl)):
            out.add("status_changes")
        if not state.get("systems"):
            out.add("system_changes")
        if not state.get("resources"):
            out.add("resource_changes")
        if not (self._fight_rules(scenario) or {}).get("events"):
            out.add("exp_events")
        return out

    def _count_by_code(self, conv_id: int, scenario: dict, user_msg: dict, reply: str, tracker: str,
                       tpl: str | None) -> tuple[list[str], set]:
        """Study and training EXP, wounds and pools given in numbers, time and weather (app/codetrack.py).
        Returns the lines to show and the second call's questions this answered."""
        user_text = user_msg["content"]
        state = self.repo.get_state(conv_id)
        changes: list[str] = []
        answered: set = set()
        fight_rules = self._fight_rules(scenario)
        if fight_rules and fight_rules.get("events"):
            cal = scenario.get("calendar") or {}
            day = self._day(scenario, state) if cal.get("enabled") and cal.get("months") else None
            if state.pop("fight_seen", False) or (state.get("fight") or {}).get("active"):
                answered.add("exp_events")  # the fight pays its own EXP
            else:
                events = codetrack.study_events(user_text, fight_rules["stats"])
                if events:
                    answered.add("exp_events")
                    changes += fights.pay_events(fight_rules, state, events, day)
        paid = user_msg["meta"].get("skills_used") or resources.is_ability(user_text)
        hp, pools = codetrack.counted(reply, list(state.get("resources") or {}))
        if hp and tracker == "full" and scenario.get("mode") != "character":
            answered.add("hp_change")
            state, lines = apply_state_updates(state, normalize_updates({"hp_change": hp}))
            changes += lines
        if paid:
            answered.add("resource_changes")  # the app already took the cost
        elif pools:
            answered.add("resource_changes")
            changes += resources.apply_tracker(state, pools)
        cal = scenario.get("calendar") or {}
        if not (cal.get("enabled") and cal.get("months")):
            language = scenario.get("language") or self.settings.get("response_language")
            when, weather = codetrack.sky(reply, language)
            if when or weather:
                said = f"{user_text} {reply}"
                if when and when != state.get("time"):
                    state["time"] = when
                    changes.append(f"Time: {when}")
                if weather and weather != state.get("weather"):
                    state["weather"] = weather
                    changes.append(f"Weather: {weather}")
                # the other one is only still a question when the words for it are there
                if when or not CLOCK_WORDS.search(said):
                    answered.add("time")
                if weather or not WEATHER_WORDS.search(said):
                    answered.add("weather")
        self.repo.save_state(conv_id, state)
        return changes, answered

    async def _track_by_code(self, conv_id: int, scenario: dict, user_msg: dict, reply: str, message_id: int,
                             tracker: str, tpl: str | None) -> tuple[dict | None, set]:
        """What code keeps instead of the second call: attitudes, promises, the exchange as a memory, and what
        _count_by_code reads. Returns the new state (None: nothing changed) and the questions answered."""
        user_text = user_msg["content"]
        counted, answered = self._count_by_code(conv_id, scenario, user_msg, reply, tracker, tpl)
        npcs = [n for n in self.repo.list_npcs(conv_id) if n.get("active", True)]
        names = [n["name"] for n in npcs]
        state = self.repo.get_state(conv_id)
        mode = scenario.get("mode", "gm_world")
        here = (state.get("present") or {}).get("here") if self._scene_on(conv_id) else None
        if here is None:
            here = names if len(names) == 1 else scene.addressed(user_text, names)
        fighting = bool((state.get("fight") or {}).get("active") or combat.active(scenario, state))
        found, notes = codetrack.read(user_text, names, [n for n in here if n in names], fighting)
        state["untracked"] = 0
        changes = counted + self._apply_relationships(conv_id, state, found, mode, self.settings.all())
        for note in notes:
            npc = self.repo.find_npc(conv_id, note["npc"])
            if npc and add_note(self.repo, npc, note["note"]):
                changes.append(f"Note on {npc['name']}: {note['note']}")
        self.repo.save_state(conv_id, state)
        said = truncate(strip_thoughts(user_text), 120)
        await self.memory.add(conv_id, f"Player: {said} | {truncate(reply.replace(chr(10), ' '), 180)}", kind="exchange",
                              importance=2, message_id=message_id, participants=canon.people_in(f"{user_text} {reply}", names))
        if not changes:
            return None, answered
        self._add_changes(message_id, changes)
        return {"state": state, "npcs": self.repo.list_npcs(conv_id), "changes": changes}, answered

    async def _analyze(self, conv_id: int, scenario: dict, exchanges: list[tuple[str, str]], message_id: int,
                       settings: dict, tracker: str = "full", only: set | None = None, remember: bool = True) -> dict | None:
        user_text, reply = exchanges[-1]
        state = self.repo.get_state(conv_id)
        npcs = self.repo.list_npcs(conv_id)
        cal = scenario.get("calendar") or {}
        cal_on = bool(cal.get("enabled") and cal.get("months"))
        tpl = self._status_template(scenario, settings)
        fight_rules = self._fight_rules(scenario)
        events = fight_rules.get("events") if fight_rules else None
        exp_stats = fight_rules["stats"] if events else None
        kept = {s["field"] for s in levels.growing(scenario, state, fight_rules)} | cardextras.not_asked(scenario, state, exchanges)
        status_lines = statusbook.tracker_lines(state, tpl, bool(fight_rules), bool(events), skip=kept) if tpl else ""
        res_line = resources.tracker_line(state)
        sys_def = scenario.get("systems") or {}
        sys_line = systems.tracker_line(sys_def, state.get("systems") or {}) if state.get("systems") else ""
        if sys_line:
            res_line = (res_line + "\n" + sys_line).strip()
        moved = bool(destination(scenario.get("places") or [], user_text))  # else the model says where the player is
        grow = levels.growing(scenario, state, fight_rules) if only is None or "stat_changes" in only else []
        if only is not None and grow:
            grow = levels.concerned(grow, exchanges, (state.get("player") or {}).get("name", "")) or grow
        prompt = self.prompts.analysis_messages(grow_line=levels.question(grow) if grow else "", scenario=scenario, state=state, npcs=npcs, exchanges=exchanges, tracker=tracker,
                                                calendar=cal if cal_on else None, status_fields=status_lines, resource_line=res_line, exp_stats=exp_stats,
                                                language=scenario.get("language") or settings.get("response_language", "en"))
        try:
            schema = analysis_schema(tracker, cal_on, bool(status_lines), bool(resources.tracker_line(state)), bool(sys_line),
                                     exp_stats=exp_stats, places=moved, only=only, grow_stats=grow)
            raw = await self.llm.chat(prompt, json_schema=schema, temperature=0.2,
                                      max_tokens=900 if tracker == "full" else 700)  # a cut JSON would lose the whole update
        except LLMError as exc:
            log.warning("State analysis failed: %s", exc)
            return None
        data = extract_json(raw)
        if data is None:
            log.warning("State analysis returned no JSON: %r", raw[:200])
            return None
        updates = normalize_updates(data)
        mode = scenario.get("mode", "gm_world")
        if tracker != "full" or mode == "character":
            # Lite tracking and character cards never touch the sheet, even if the model returns such fields.
            for key in ("hp_change", "gold_change"):
                updates[key] = 0
            updates["inventory_add"] = updates["inventory_remove"] = updates["quests"] = []
            updates["new_locations"] = []
        updates["gold_change"] = 0  # money and items: the reply's tags and the buttons, never the tracker
        updates["inventory_add"] = updates["inventory_remove"] = []
        if mode != "character":
            updates["relationship_changes"] = involved_changes(updates["relationship_changes"], exchanges)

        updates["scene_mood"] = ""  # code names the mood
        updates["new_npcs"] = []  # code spots new names and offers them (an "Add" button)
        if moved:
            updates["location"] = ""  # code already moved the player to the card place they named
        if cal_on:
            updates["time"] = ""  # the app's clock decides the time of day
            if cal.get("climate", "temperate") != "none":
                updates["weather"] = ""  # and the weather
        new_state, changes = apply_state_updates(state, updates)
        new_state["untracked"] = 0
        if status_lines:
            reported = updates.get("status_changes", [])
            if events:
                counted = counted_bars(fight_rules, new_state)
                reported = [c for c in reported if c["field"].strip() not in counted]
            stepped = {s["field"] for s in levels.growing(scenario, new_state, fight_rules)}
            reported = [c for c in reported if c["field"].strip() not in stepped]
            changes += statusbook.apply_changes(new_state, tpl, reported)
            cardstats.enforce(scenario, new_state)
        if res_line and not any(resources.is_ability(u) for u, _ in exchanges):
            changes += resources.apply_tracker(new_state, updates.get("resource_changes", []))  # the app counted \u2728 turns
        if sys_line and new_state.get("systems"):
            day = worldtime.day_number(scenario, new_state)
            changes += systems.apply_changes(sys_def, new_state["systems"],
                                             [{**c, "day": day} if c.get("step") else c for c in updates.get("system_changes", [])])
        fought = new_state.pop("fight_seen", False) or (new_state.get("fight") or {}).get("active")
        if grow:
            day = self._day(scenario, new_state) if cal_on else None
            changes += levels.apply(scenario, new_state, data.get("stat_changes"), fight_rules, day, exchanges)
        if events and not fought:
            day = self._day(scenario, new_state) if cal_on else None
            changes += fights.pay_events(fight_rules, new_state, updates["exp_events"], day)
        self.repo.save_state(conv_id, new_state)

        changes += self._apply_relationships(conv_id, new_state, updates["relationship_changes"], mode, settings)

        for cn in updates.get("character_notes", []):  # the Aedo's own notes (marked ✒), beside the player's
            npc = self.repo.find_npc(conv_id, cn["npc"])
            if npc and add_note(self.repo, npc, cn["note"]):
                changes.append(f"Note on {npc['name']}: {cn['note']}")

        added = 0
        for mem in updates["memories"]:
            if await self.memory.add(conv_id, mem["text"], kind="event", importance=mem["importance"], message_id=message_id,
                                     participants=mem.get("characters")):
                added += 1
        if remember and added == 0 and not updates["memories"]:
            await self._remember_exchange(conv_id, user_text, reply, message_id)

        self._add_changes(message_id, changes)
        return {"state": new_state, "npcs": self.repo.list_npcs(conv_id), "changes": changes, "memories_added": added}

    async def _maybe_summarize(self, conv_id: int, settings: dict, room: int | None = None) -> str | None:
        """Fold the oldest rounds into the summary, in BLOCKS.

        The last `recent_rounds` rounds stay word for word. Once that window is full, a whole block of the
        oldest rounds is folded at once, so for the next few turns the start of the prompt stays identical
        and the model can reuse its earlier work instead of rereading everything. `room` is what the last prompt
        had left for the story: a big card leaves much less than half the window, and no round may fall out of the
        prompt before it is in the summary.
        """
        conv = self.repo.get(conv_id)
        rows = [r for r in aedo_desk.without_ooc(self.repo.list_messages(conv_id, after_id=conv["summary_upto"]))
                if not r["meta"].get("opening")]
        max_msgs = max(4, int(settings["recent_rounds"]) * 2)
        block_msgs = max(2, int(settings["fold_block_rounds"]) * 2)
        history_budget = (int(settings["context_window"]) - reply_token_limit(settings)) * 0.5
        total = sum(estimate_tokens(r["content"]) + 6 for r in rows)
        over_count = len(rows) > max_msgs
        limit = history_budget * 0.85
        if room is not None:
            limit = min(limit, room * 0.9)  # 0.9: the next message of yours has to fit too
        over_tokens = total > limit
        if not (over_count or over_tokens):
            return None
        fold = max(block_msgs, len(rows) - max_msgs) if over_count else 0
        if over_tokens:  # long replies or little room: fold until about a third of it is free again
            by_size, remaining = 0, total
            for r in rows:
                if remaining <= limit * FOLD_DOWN_TO:
                    break
                remaining -= estimate_tokens(r["content"]) + 6
                by_size += 1
            fold = max(fold, by_size, 2)
        fold = min(fold, len(rows) - 2)  # never fold the latest exchange
        fold -= fold % 2                 # whole rounds only
        # a small room would mean a summary after every reply: wait for two rounds (one may be missing for one turn)
        if fold < (2 if over_count else MIN_FOLD):
            return None
        old = rows[:fold]
        # app/codetrack.py: rebuilt from the messages every time, so nothing invented stays in it
        told = aedo_desk.without_ooc(self.repo.list_messages(conv_id))
        summary = codetrack.summary([r for r in told if r["id"] <= old[-1]["id"]],
                                    [n["name"] for n in self.repo.list_npcs(conv_id)], int(settings["summary_char_budget"]))
        self.repo.set_summary(conv_id, summary, old[-1]["id"])
        return summary
