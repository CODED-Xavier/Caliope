"""The story summary is written by code from what was actually said: the model used to continue the story instead."""
import unittest

from app import codetrack

from tests.test_core import collect, make_services


def turn(i, role, content):
    return {"id": i, "role": role, "content": content, "meta": {}}


class ByCode(unittest.TestCase):
    ROWS = [turn(1, "user", '"Where is the dual path stand?" \'I hope nobody laughs\''),
            turn(2, "assistant", '[[show: Agnes | Happy]]\n*Agnes turns around.* "Welcome." *She points at the table.*'),
            turn(3, "user", "I sign the paper."),
            turn(4, "assistant", "The ink dries at once. Wren watches from the door.")]

    def test_what_you_said_how_it_began_and_who_was_there(self):
        self.assertEqual(codetrack.summary(self.ROWS, ["Agnes", "Wren"], 1500),
                         '- You: "Where is the dual path stand?" → Agnes turns around. (with Agnes)\n'
                         "- You: I sign the paper. → The ink dries at once. (with Wren)")

    def test_the_oldest_rounds_go_first_when_it_is_full(self):
        got = codetrack.summary(self.ROWS, [], 80)
        self.assertEqual(got, "- You: I sign the paper. → The ink dries at once.")

    def test_nothing_to_tell(self):
        self.assertEqual(codetrack.summary([], [], 1500), "")


class InTheGame(unittest.IsolatedAsyncioTestCase):
    async def test_no_model_call_and_an_old_summary_is_rebuilt(self):
        s = make_services()
        s.settings.update({"state_tracking": False, "recent_rounds": 3, "fold_block_rounds": 1})
        cid = s.conversations.create(s.scenarios.create({"name": "S", "mode": "gm_world", "npcs": []}))["id"]
        s.engine.llm.reply = "The hall is quiet."
        for i in range(3):
            await collect(s.engine.send(cid, f"Action {i}"))
        s.conversations.set_summary(cid, "An invented scene with a crossbow.", 0)
        calls = len(s.engine.llm.chat_calls)
        for i in range(3, 9):
            await collect(s.engine.send(cid, f"Action {i}"))
        conv = s.conversations.get(cid)
        self.assertEqual(len(s.engine.llm.chat_calls), calls)
        self.assertGreater(conv["summary_upto"], 0)
        self.assertNotIn("crossbow", conv["summary"])
        self.assertTrue(conv["summary"].startswith("- You: Action 0 → The hall is quiet."), conv["summary"])


if __name__ == "__main__":
    unittest.main()
