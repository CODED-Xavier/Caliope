"""The summary is the dearest work after a reply: it is asked short, capped, and never ends mid-sentence."""
import unittest

from tests.test_core import FakeLLM, make_services


class Recorder(FakeLLM):
    def __init__(self, answer):
        super().__init__()
        self.answer, self.asked = answer, []

    async def chat(self, messages, json_schema=None, **kw):
        self.asked.append((messages, kw))
        return self.answer


class ShortSummary(unittest.IsolatedAsyncioTestCase):
    async def summarize(self, answer, max_chars=1500):
        llm = Recorder(answer)
        s = make_services(llm)
        text = await s.engine._summarize("", ["Player: I open the door."], "en", max_chars)
        return text, llm.asked[0]

    async def test_asked_short_and_capped(self):
        _, (messages, kw) = await self.summarize("Aria opened the door.")
        self.assertIn("at most 150 words", messages[0]["content"])
        self.assertEqual(kw["max_tokens"], 300)

    async def test_a_bigger_budget_gets_more_room_up_to_a_limit(self):
        _, (_, kw) = await self.summarize("x.", max_chars=6000)
        self.assertEqual(kw["max_tokens"], 500)

    async def test_a_cut_answer_ends_at_a_whole_sentence(self):
        text, _ = await self.summarize("Aria opened the door. Wren followed her in. Then the lamps went")
        self.assertEqual(text, "Aria opened the door. Wren followed her in.")


if __name__ == "__main__":
    unittest.main()
