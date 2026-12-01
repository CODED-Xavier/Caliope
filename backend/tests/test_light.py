"""A lighter model: one warm-up, summaries in blocks, and attitudes, promises and memories kept by code."""
import asyncio
import unittest

from app import codetrack

from tests.test_core import collect, make_services

CAST = ["Vesna", "Wren"]


def rel(text, present=("Vesna",), fighting=False):
    return [(c["npc"], c["event"]) for c in codetrack.read(text, CAST, list(present), fighting)[0]]


def notes(text, present=("Vesna",)):
    return [(c["npc"], c["note"]) for c in codetrack.read(text, CAST, list(present), False)[1]]


class Attitudes(unittest.TestCase):
    def test_what_you_do_to_someone(self):
        for text, event in (('"Thank you so much."', "kind_words"), ("I help Vesna carry the books.", "helped"),
                            ("I protect Vesna.", "defended"), ("I attack Vesna.", "attacked"), ('"Obrigado, Vesna."', "kind_words"),
                            ("Eu ajudo a Vesna.", "helped"), ("I give Vesna a small gift.", "gift"),
                            ('"I am sorry."', "respected"), ("I mock Vesna.", "mocked"), ("Ameaço a Vesna.", "threatened")):
            self.assertEqual(rel(text), [("Vesna", event)], text)

    def test_when_in_doubt_nothing(self):
        for text in ('"Can you help me?"', "I don't thank her.", "I attack the goblin.", "'I should thank Vesna'",
                     "/thank Vesna", "I look around."):
            self.assertEqual(rel(text), [], text)
        self.assertEqual(rel('"Thank you."', present=("Vesna", "Wren")), [])
        self.assertEqual(rel("I attack Vesna.", fighting=True), [])

    def test_promises_are_noted(self):
        self.assertEqual(notes('"I promise I will come back."'), [("Vesna", "The player said: I promise I will come back.")])
        self.assertEqual(notes('"Juro que volto, Wren."', present=("Vesna", "Wren")),
                         [("Wren", "The player said: Juro que volto, Wren.")])
        self.assertEqual(notes('"I never promise anything."'), [])


class InTheGame(unittest.IsolatedAsyncioTestCase):
    def game(self, **settings):
        s = make_services()
        s.settings.update({"tracker_skip": True, "auto_summary": False, **settings})
        data = {"name": "Light", "mode": "gm_world", "features": {"tracker": "full"},
                "npcs": [{"name": "Vesna"}, {"name": "Wren"}], "opening_message": "Vesna smiles."}
        return s, s.conversations.create(s.scenarios.create(data))["id"]

    async def test_thanks_and_promises_need_no_second_call(self):
        s, cid = self.game()
        s.engine.llm.reply = "Vesna nods."
        await collect(s.engine.send(cid, '"Thank you, Vesna. I promise to return."'))
        self.assertEqual(s.engine.llm.chat_calls, [])
        vesna = s.conversations.find_npc(cid, "Vesna")
        self.assertEqual(vesna["relationship"], 4)
        self.assertIn("I promise to return", vesna["notes"])
        self.assertTrue(await s.memory.search(cid, "Vesna return"))
        s.engine.undo(cid)
        self.assertEqual(s.conversations.find_npc(cid, "Vesna")["relationship"], 0)

    async def test_the_model_is_still_asked_about_the_rest(self):
        s, cid = self.game()
        s.engine.llm.reply = "The blade leaves a deep wound on your arm."
        await collect(s.engine.send(cid, "I wait."))
        self.assertEqual(len(s.engine.llm.chat_calls), 1)
        schema = str(s.engine.llm.chat_calls[0][1])
        self.assertNotIn("relationship_changes", schema)
        self.assertNotIn("character_notes", schema)

    async def test_switched_off_the_model_does_it_as_before(self):
        s, cid = self.game(tracker_by_code=False)
        s.engine.llm.reply = "Vesna nods."
        await collect(s.engine.send(cid, '"Thank you, Vesna."'))
        self.assertEqual(len(s.engine.llm.chat_calls), 1)

    async def test_the_story_is_read_ahead_once_per_turn(self):
        s, cid = self.game(ai_engine="builtin", auto_summary=True)
        calls = []

        async def warm(conv_id):
            calls.append(conv_id)
            return True

        s.engine.warm = warm
        await collect(s.engine.send(cid, "I wait."))
        await asyncio.sleep(0)
        self.assertEqual(calls, [cid])


if __name__ == "__main__":
    unittest.main()
