"""The eight errors of the 01/12/2026 full audit (the screen's one is in frontend/test/portraits.test.mjs)."""
import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import arsenal, cardextras, combat, runtime
from app.state import normalize_state
from tests.test_core import FakeLLM, collect, make_services


class _Proc:
    pid = 1

    def __init__(self):
        self.code = None

    def poll(self):
        return self.code

    def terminate(self):
        self.code = 1

    def wait(self, timeout=None):
        return 1


class StopWhileLoading(unittest.IsolatedAsyncioTestCase):
    async def test_stop_does_not_start_the_engine_again(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        tmp = Path(folder.name)
        (tmp / "m.gguf").write_bytes(b"x")

        async def never_ready(url):
            return 503

        engine = runtime.EngineManager(lambda: {"ai_engine": "builtin", "engine_model_path": str(tmp / "m.gguf")},
                                       http_get=never_ready)
        launched = []

        def spawn(cmd):
            launched.append(_Proc())
            return launched[-1]

        engine._spawn, engine._kill_stale, engine._rotate_log = spawn, lambda: None, lambda: None
        with mock.patch.object(runtime, "server_binary", lambda *a: tmp / "llama-server"), \
                mock.patch.multiple(runtime, SLOT_DIR=tmp / "slots", PID_PATH=tmp / "pid", LOG_PATH=tmp / "log"):
            task = asyncio.create_task(engine.start())
            await asyncio.sleep(0.2)
            await engine.stop()
            await asyncio.wait_for(task, 5)
        self.assertEqual(len(launched), 1)
        self.assertEqual(engine.state, "stopped")


class MoveWithoutOwner(unittest.TestCase):
    def test_the_move_is_shown_and_not_kept(self):
        text, found = arsenal.take_from_reply("[[move: | Fang]]", [{"name": "Brann Vale"}], "Ilse")
        self.assertEqual((text, found), ("**『Fang』**", []))


class Restart(unittest.TestCase):
    def test_own_skills_memory_box_and_sheet_choices_come_back(self):
        s = make_services()
        card = s.scenarios.create({"name": "R", "mode": "gm_world", "opening_message": "Go.", "systems": {
            "stats": [{"key": "Origin", "kind": "choice", "options": ["Farm", "City"], "start": "Farm"}]}})
        conv = s.conversations.create(card, abilities=[{"name": "Soul Forge"}], systems_state={"values": {"Origin": "City"}})
        s.conversations.set_pinned(conv["id"], "Never forget the oath.", 2000)
        state = normalize_state(s.conversations.get_state(conv["id"]))  # an edit in the Sheet tab keeps the record
        state["systems"]["values"]["Origin"] = "Farm"  # changed in play
        s.conversations.save_state(conv["id"], state)
        new = s.conversations.restart(conv["id"], card)
        fresh = s.conversations.get_state(new["id"])
        self.assertEqual([a["name"] for a in fresh["abilities"]], ["Soul Forge"])
        self.assertEqual(fresh["systems"]["values"]["Origin"], "City")
        self.assertEqual(s.conversations.get(new["id"])["pinned_memory"], "Never forget the oath.")


class SavePointIds(unittest.IsolatedAsyncioTestCase):
    async def test_a_deleted_characters_number_is_not_reused(self):
        s = make_services(FakeLLM())
        card = s.scenarios.create({"name": "F", "mode": "gm_cast", "opening_message": "Go.", "npcs": [{"name": "Dara"}]})
        a, b = s.conversations.create(card), s.conversations.create(card)
        await collect(s.engine.send(a["id"], "I wait."))
        await collect(s.engine.send(b["id"], "I wait."))
        s.conversations.delete_npc(s.conversations.list_npcs(b["id"])[-1]["id"])
        s.engine.fork(a["id"], s.conversations.list_messages(a["id"])[-1]["id"])
        s.engine.undo(b["id"])
        self.assertEqual([n["name"] for n in s.conversations.list_npcs(b["id"])], ["Dara"])


class FightPanel(unittest.TestCase):
    CARD = {"card_stats": {"stats": [{"name": "Body", "kind": "ladder", "rungs": ["D", "C", "B", "A"]}]},
            "npcs": [{"name": "Brann", "stats": {"Body": "A"}}, {"name": "Tolan"}]}
    NPCS = [{"name": "Brann", "description": ""}, {"name": "Tolan", "description": ""}]

    def state(self, opponent):
        return {"fight": {"active": True, "opponent": opponent}, "fight_style": "challenging"}

    def test_changing_the_opponent_reads_the_cards_attributes(self):
        state = self.state("Tolan")
        combat.edit(self.CARD, state, self.NPCS, {"action": "opponent", "name": "Brann"})
        self.assertEqual(state["fight_values"]["Brann"], {"Body": "A"})

    def test_the_panel_shows_them_before_anything_is_remembered(self):
        shown = combat.view(self.CARD, self.state("Brann"), self.NPCS)["fight"]["values"]
        self.assertEqual([(v["name"], v["value"]) for v in shown], [("Body", "A")])


class PortugueseWait(unittest.IsolatedAsyncioTestCase):
    async def test_esperar_moves_the_story_like_wait(self):
        for command in ("/wait 2 hours", "/esperar 2 horas"):
            s = make_services(FakeLLM())
            card = s.scenarios.create({"name": "C", "mode": "gm_world", "opening_message": "Go.",
                                       "calendar": {"enabled": True}})
            conv = s.conversations.create(card)
            await collect(s.engine.send(conv["id"], command))
            mine, reply = s.conversations.list_messages(conv["id"])[-2:]
            self.assertTrue(mine["content"].startswith("⏳"), command)
            self.assertFalse(reply["meta"].get("ooc"), command)


class EndingsWithEveryoneHostile(unittest.TestCase):
    def test_only_endings_that_ask_for_closeness_need_it(self):
        card = {"endings": [{"name": "Exile", "condition": "x", "from_turn": 5},
                            {"name": "Wedding", "condition": "y", "from_turn": 5, "affinity": 50}]}
        names = [e["name"] for e in cardextras.eligible(card, {}, 10, [{"relationship": -60}])]
        self.assertEqual(names, ["Exile"])


if __name__ == "__main__":
    unittest.main()
