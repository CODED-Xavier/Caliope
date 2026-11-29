"""The engine's memory: 8-bit working memory, and a game's beginning saved to disk and loaded back."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from app import runtime
from tests.test_core import FakeLLM, make_services, new_game


class SlotLLM(FakeLLM):
    def __init__(self):
        super().__init__()
        self.slots: list[tuple[str, str]] = []

    async def slot(self, action, filename):
        self.slots.append((action, filename))
        if action == "save":
            (runtime.SLOT_DIR / filename).write_bytes(b"x")
        return True


class PrefixTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.before = runtime.SLOT_DIR
        runtime.SLOT_DIR = Path(tempfile.mkdtemp())
        self.llm = SlotLLM()
        self.s = make_services(self.llm)
        self.s.settings.update({"ai_engine": "builtin"})
        self.s.engine.runtime = SimpleNamespace(generation=1)
        self.cid = new_game(self.s)

    def tearDown(self):
        runtime.SLOT_DIR = self.before

    async def test_saved_once_then_loaded_after_the_engine_restarts(self):
        self.assertTrue(await self.s.engine.warm(self.cid))
        self.assertEqual([a for a, _ in self.llm.slots], ["save"])
        await self.s.engine.warm(self.cid)  # the same game, already in memory
        self.assertEqual(len(self.llm.slots), 1)
        self.s.engine.runtime.generation = 2  # a new start: the memory is empty
        await self.s.engine.warm(self.cid)
        self.assertEqual(self.llm.slots[-1], ("restore", self.llm.slots[0][1]))

    async def test_only_the_newest_files_are_kept(self):
        for i in range(5):
            await self.s.engine._save_prefix(f"{i}.bin")
        self.assertLessEqual(len(list(runtime.SLOT_DIR.glob("*.bin"))), 3)

    async def test_off_by_setting(self):
        self.s.settings.update({"engine_keep_prefix": False})
        await self.s.engine.warm(self.cid)
        self.assertEqual(self.llm.slots, [])


class CommandTests(unittest.TestCase):
    def test_compact_memory_and_saved_slots(self):
        cmd = runtime.build_command(Path("llama-server"), "m.gguf", 8192, 8091, "auto")
        self.assertEqual(cmd[cmd.index("-ctk") + 1], "q8_0")
        self.assertIn("--slot-save-path", cmd)
        self.assertNotIn("-ctk", runtime.build_command(Path("llama-server"), "m.gguf", 8192, 8091, "auto", compact=False))
        self.assertNotIn("-ctk", runtime.build_command(Path("x"), "e.gguf", 2048, 8092, "all", embedding=True))


if __name__ == "__main__":
    unittest.main()
