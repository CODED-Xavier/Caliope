"""The app's private notes never end up in a reply, even when the model copies them out."""
import unittest

from app import canon
from app.engine import stop_words
from tests.test_core import FakeLLM, collect, make_services, new_game

# the shape of a real leak (Stheno 8B): the story, then the app's own blocks
LEAK = ("\"Come, let me show you the dormitory.\"\n\nHer heart races at having you here.\n\n"
        "[[GM notes - private]]\n\nThe player has asked to see a weapon.\n- The player's sheet (kept by the app)\n"
        "Origin Commoner | Gold 30")
STORY = "\"Come, let me show you the dormitory.\"\n\nHer heart races at having you here."


class CutTests(unittest.TestCase):
    def test_everything_from_the_notes_on_is_cut(self):
        self.assertEqual(canon.cut_notes(LEAK), STORY)
        self.assertEqual(canon.cut_notes("Hi.\n[GM notes - private, never quote them]\nsecret"), "Hi.")
        self.assertEqual(canon.cut_notes("Hi.\n\n**GM notes:** secret"), "Hi.")
        self.assertEqual(canon.cut_notes("Hi.\n["), "Hi.")  # what is left when the model is stopped mid-marker

    def test_notes_copied_before_the_story_leave_the_story(self):
        text = "[GM notes - private, never quote them]\nsecret\n[End of GM notes]\n\nShe smiles."
        self.assertEqual(canon.cut_notes(text), "She smiles.")

    def test_story_text_is_not_touched(self):
        for text in ("The GM notes nothing.", "[[show: Emily | Happy]]\nShe reads her notes.", "He hands you [a note]."):
            self.assertEqual(canon.cut_notes(text), text)

    def test_the_model_is_stopped_there(self):
        self.assertIn("\n[[GM notes", stop_words("Aster"))
        self.assertIn("\n[GM notes", stop_words("Aster"))


class ReplyTests(unittest.IsolatedAsyncioTestCase):
    async def test_a_leaked_reply_is_saved_clean(self):
        llm = FakeLLM()
        s = make_services(llm)
        cid = new_game(s)
        llm.reply = LEAK
        await collect(s.engine.send(cid, "Hello."))
        self.assertEqual(s.conversations.list_messages(cid)[-1]["content"], STORY)


if __name__ == "__main__":
    unittest.main()
