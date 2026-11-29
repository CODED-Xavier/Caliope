"""Every way a reply ends (sent, continued, stopped) goes through the same clean-up and can be undone."""
import unittest

from app import statusbook
from tests.test_core import collect, make_services, new_game


class StopsHalfway:
    """The model writes its words, then the connection drops (the same path as pressing Stop)."""

    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, messages, stop=None, **kw):
        from app.llm import LLMError
        async for piece in self.inner(messages, stop=stop, **kw):
            yield piece
        raise LLMError("connection lost")


class ReplyCleanupTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.s = make_services()
        self.cid = new_game(self.s, kind="roleplay", features={"tracker": "off"})
        self.player = self.s.conversations.get_state(self.cid)["player"]["name"]

    async def test_undo_forgets_who_the_removed_reply_introduced(self):
        npc = self.s.conversations.add_npc(self.cid, "Quillon", met=False)
        npc_id = npc["id"]
        met = lambda: next(n for n in self.s.conversations.list_npcs(self.cid) if n["id"] == npc_id)["met"]
        self.s.llm.reply = 'Quillon says, "Welcome." Quillon bows.'
        await collect(self.s.engine.send(self.cid, "hello"))
        self.assertTrue(met())
        self.s.engine.undo(self.cid)
        self.assertFalse(met())

    async def test_continue_never_speaks_for_you(self):
        await collect(self.s.engine.send(self.cid, "hello"))
        self.s.llm.reply = f'The fire crackles.\n{self.player}: "I give up."'
        await collect(self.s.engine.continue_reply(self.cid))
        reply = self.s.conversations.last_message(self.cid)["content"]
        self.assertIn("The fire crackles.", reply)
        self.assertNotIn("I give up", reply)
        self.assertTrue(self.s.llm.stream_kwargs[-1]["stop"], "Continue has no stop words")

    async def test_a_stopped_reply_is_cleaned_and_can_be_undone(self):
        self.s.llm.reply = f'She raises her blade. [[move: Mira | Crimson Fang]]\n{self.player}: "I run."\nSteel rings. [[mo'
        self.s.llm.stream_chat = StopsHalfway(self.s.llm.stream_chat)
        await collect(self.s.engine.send(self.cid, "draw"))
        last = self.s.conversations.last_message(self.cid)
        self.assertTrue(last["meta"]["interrupted"])
        self.assertNotIn("[[", last["content"])
        self.assertNotIn("I run", last["content"])
        self.assertTrue(last["snapshot"], "no undo copy")


class SummaryKeepsUpTests(unittest.IsolatedAsyncioTestCase):
    async def test_a_big_card_never_drops_rounds_before_they_are_summarized(self):
        s = make_services()
        s.settings.update({"state_tracking": False, "recent_rounds": 20, "context_window": 8192})
        cid = new_game(s, kind="roleplay", features={"tracker": "off"},
                       information={"description": "The academy keeps its own old customs and rules. " * 220})
        s.llm.reply = "The corridor is long and the lamps are low. " * 30
        for i in range(14):
            upto = s.conversations.get(cid)["summary_upto"]
            waiting = [m["content"] for m in s.conversations.list_messages(cid, after_id=upto)
                       if m["role"] == "user"] + [f"Move number {i}."]
            await collect(s.engine.send(cid, f"Move number {i}."))
            sent = "\n".join(m["content"] for m in s.llm.stream_calls[-1])
            gone = [text for text in waiting if text not in sent]
            self.assertEqual(gone, [], f"turn {i}: neither in the prompt nor in the summary")
        self.assertGreater(s.conversations.get(cid)["summary_upto"], 0)


class CommandWordTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_the_exact_command_word_counts(self):
        s = make_services()
        cid = new_game(s, features={"tracker": "off"})
        for text in ("/rolling on the floor, what happens?", "/waiting for her, is that fine?"):
            events = await collect(s.engine.send(cid, text))
            self.assertFalse([e for e in events if e["type"] in ("dice", "error")], text)
            self.assertTrue(s.conversations.last_message(cid)["meta"].get("ooc"), text)  # a question to the Aedo
        events = await collect(s.engine.send(cid, "/roll 1d20"))
        self.assertTrue([e for e in events if e["type"] == "dice"])


if __name__ == "__main__":
    unittest.main()
