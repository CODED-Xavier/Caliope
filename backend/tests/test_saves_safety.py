"""Audit stage 2: save points, translation marks, renaming what is not there."""
import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import jukebox, rulebooks, runtime, statusbook
from app.conversations import NotFound
from app.translate import translate
from tests.test_cantos import ChronicleLLM
from tests.test_core import FakeLLM, collect, make_services, new_game


class SavePointTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.s = make_services(ChronicleLLM())
        self.cid = new_game(self.s, "gm_world")
        for text in ("I walk to the gates.", "I talk to Kael."):
            await collect(self.s.engine.send(self.cid, text))

    def replies(self, cid):
        return [m["id"] for m in self.s.conversations.list_messages(cid) if m["role"] == "assistant"]

    def picture(self, message_id, url):
        self.s.cantos.keep(self.cid, message_id, {"url": url}, {"location": url})

    async def test_fork_keeps_closed_cantos_and_pictures(self):
        await self.s.cantos.close(self.cid)
        await collect(self.s.engine.send(self.cid, "Next morning, I train."))
        point = self.replies(self.cid)[-1]
        self.picture(point, "gates.png")
        await collect(self.s.engine.send(self.cid, "I go to sleep."))
        self.picture(self.replies(self.cid)[-1], "later.png")

        new = self.s.conversations.fork(self.cid, point)

        cantos = self.s.cantos.list(new)
        self.assertEqual([c["label"] for c in cantos], ["Canto I", "Canto II"])
        self.assertEqual(cantos[0]["title"], "The Crooked Lantern Inn")
        self.assertIn("I talk to Kael", cantos[0]["chronicle"])
        self.assertEqual([c["messages"] for c in cantos], [c["messages"] for c in self.s.cantos.list(self.cid)][:1] + [2])
        pictures = self.s.cantos.gallery(new)
        self.assertEqual([p["url"] for p in pictures], ["gates.png"])
        self.assertEqual(pictures[0]["message_id"], self.replies(new)[-1])

    async def test_fork_inside_a_closed_canto_reopens_it(self):
        point = self.replies(self.cid)[0]
        await self.s.cantos.close(self.cid)

        new = self.s.conversations.fork(self.cid, point)

        cantos = self.s.cantos.list(new)
        self.assertEqual([c["label"] for c in cantos], ["Canto I"])
        self.assertIsNone(cantos[0]["closed_at"])
        self.assertEqual(cantos[0]["chronicle"], "")


class RenameTests(unittest.TestCase):
    def test_renaming_what_is_not_there(self):
        s = make_services()
        with self.assertRaises(NotFound):
            s.cantos.rename(999, "x")
        with self.assertRaises(NotFound):
            s.cantos.rename_picture(999, "x")


class Shouting(FakeLLM):
    """A 'translation' that upper-cases the text it was given."""

    async def chat(self, messages, json_schema=None, **kw):
        return messages[-1]["content"].split("TEXT:\n", 1)[1].upper()


class TranslateMarksTests(unittest.IsolatedAsyncioTestCase):
    async def test_branch_marks_stay_as_written(self):
        text = ("You arrive at the gates.\n"
                "[if House: Ember | Tide]\n"
                "Your banner waits for you.\n"
                "[else]\n"
                "Nobody waits for you.\n"
                "[end]\n"
                "[one of]\n"
                "[if not Rank: novice] A bell rings twice.\n"
                "Rain begins to fall.\n"
                "[end]")
        out = await translate(Shouting(), text)
        self.assertEqual(out, ("YOU ARRIVE AT THE GATES.\n"
                               "[if House: Ember | Tide]\n"
                               "YOUR BANNER WAITS FOR YOU.\n"
                               "[else]\n"
                               "NOBODY WAITS FOR YOU.\n"
                               "[end]\n"
                               "[one of]\n"
                               "[if not Rank: novice] A BELL RINGS TWICE.\n"
                               "RAIN BEGINS TO FALL.\n"
                               "[end]"))




class StaleEngineTests(unittest.TestCase):
    def run_cleanup(self, names: dict) -> list[int]:
        pid_file = Path(tempfile.mkdtemp()) / "engine.pid"
        pid_file.write_text(json.dumps(list(names)))
        killed: list[int] = []
        with mock.patch.object(runtime, "PID_PATH", pid_file), \
                mock.patch.object(runtime, "_process_name", lambda pid: names[pid]), \
                mock.patch.object(runtime, "_end_process", killed.append):
            runtime.EngineManager._kill_stale()
        return killed

    def test_only_a_process_that_is_still_the_engine_is_closed(self):
        self.assertEqual(self.run_cleanup({11: "llama-server.exe", 12: "notepad.exe", 13: "", 14: "llama-server"}), [11, 14])

    def test_the_name_of_a_running_process_is_found(self):
        self.assertIn("python", runtime._process_name(os.getpid()).lower())
        self.assertEqual(runtime._process_name(99999999), "")


@unittest.skipUnless(importlib.util.find_spec("fastapi"), "FastAPI is not installed here")
class UploadLimitTests(unittest.TestCase):
    def test_one_limit_for_songs_and_rulebooks(self):
        from app import main
        self.assertEqual(main.UPLOAD_LIMITS["music"], jukebox.MAX_AUDIO_BYTES)
        self.assertEqual(main.UPLOAD_LIMITS["rulebook"], rulebooks.MAX_UPLOAD_BYTES)




class StatusBlockTests(unittest.TestCase):
    def test_a_full_bar_in_the_block_raises_the_grade(self):
        template = "INFO\n- Body: [Grade] [[X]/100]\nTier: [Tier]"
        state: dict = {}
        statusbook.harvest(state, template, "INFO\n- Body: C- [115/100]\nTier: Bronze")
        self.assertEqual(state["card_status"], {"Body": "C [15/100]", "Tier": "Bronze"})


if __name__ == "__main__":
    unittest.main()
