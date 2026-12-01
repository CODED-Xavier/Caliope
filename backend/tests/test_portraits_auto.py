"""Pictures for characters the model forgot to tag (Rowena, Sabine, Vesna in Vellmar), and story facts the player
fixes with the Aedo ("/fix Ilse is the Oracle, not Ysmay")."""
import unittest

from app import portraits
from tests.test_core import FakeLLM, collect, make_services, new_game


def npc(name, n=6):
    moods = [{"n": i, "label": lab, "url": f"/api/uploads/{name}{i}.png"} for i, lab in
             enumerate(["Standard", "Happy", "Sad", "Angry", "Disgusted/Very Angry", "Blushing"][:n], start=1)]
    return {"id": hash(name) % 1000, "name": name, "portraits": {"default": f"/api/uploads/{name}.png", "moods": moods}}


CAST = [npc("Rowena"), npc("Sabine"), npc("Vesna"), npc("Professor Quennell"), {"id": 9, "name": "Nobody"}]


class AutoTests(unittest.TestCase):
    def test_speakers_get_their_picture(self):
        story = ('Rowena smirks, clearly unimpressed. "Rowena Falk," she responds curtly.\n\n'
                 'Sabine laughs softly beside her. "Don\'t mind her."\n\nA bell rings somewhere.')
        text, meta, _ = portraits.process_reply(story, CAST)
        self.assertEqual(list(meta["portraits"]), ["Rowena|Happy", "Sabine|Happy"])
        self.assertLess(text.index("[[show: Rowena"), text.index("Rowena smirks"))

    def test_mood_from_the_paragraph_for_each_speaker(self):
        story = ('Vesna glares at you. "Move."\n\nRowena blushes. "W-what?"\n\nSabine sighs. "Again?"')
        _, meta, _ = portraits.process_reply(story, CAST)
        self.assertEqual(list(meta["portraits"]), ["Vesna|Angry", "Rowena|Blushing", "Sabine|Sad"])

    def test_tagged_replies_are_left_alone(self):
        _, meta, _ = portraits.process_reply('[[show: Sabine | Sad]]\nSabine looks down. "Sorry."\nRowena nods. "Fine."', CAST)
        self.assertEqual(list(meta["portraits"]), ["Sabine|Sad"])

    def test_a_name_in_passing_is_not_a_scene(self):
        _, meta, _ = portraits.process_reply("You think of Vesna for a moment, then walk on.", CAST)
        self.assertNotIn("portraits", meta)


class FixTests(unittest.IsolatedAsyncioTestCase):
    async def test_fix_command_and_fact_lines(self):
        llm = FakeLLM()
        s = make_services(llm)
        cid = new_game(s)
        await collect(s.engine.send(cid, "/fix Ilse is the Oracle, not Ysmay"))
        st = s.conversations.get_state(cid)
        self.assertEqual(st["corrections"], ["Ilse is the Oracle, not Ysmay"])
        last = s.conversations.list_messages(cid)[-1]
        self.assertIn("📌", last["content"])
        llm.reply = "Right, my mistake: Ilse is the Oracle.\nFACT: The Oracle is Ilse, Ysmay is a noble."
        await collect(s.engine.send(cid, "/the oracle was Ilse, not Ysmay!"))
        st = s.conversations.get_state(cid)
        self.assertEqual(st["corrections"], ["Ilse is the Oracle, not Ysmay"])  # the model's guess is not saved
        last = s.conversations.list_messages(cid)[-1]
        self.assertNotIn("FACT:", last["content"])
        llm.reply = "The story goes on."
        await collect(s.engine.send(cid, "I look around."))
        prompt = "\n".join(m["content"] for m in llm.stream_calls[-1])
        self.assertIn("Ilse is the Oracle, not Ysmay", prompt)


    async def test_correction_redoes_the_last_reply_with_the_fact(self):
        llm = FakeLLM()
        s = make_services(llm)
        cid = new_game(s)
        llm.reply = '"Rowena, Second Princess of House Ashcombe," she says.'
        await collect(s.engine.send(cid, "And your name is?"))
        before = s.conversations.list_messages(cid)
        llm.reply = '"Rowena, Second Princess of the Empire," she says. Ysmay is her older sister.'
        events = await collect(s.engine.send(cid, "/correction Rowena is the Second Princess of the Empire, not a Ashcombe"))
        after = s.conversations.list_messages(cid)
        self.assertEqual(len(after), len(before))  # the wrong reply was replaced, nothing added
        self.assertEqual(after[-2]["content"], "And your name is?")  # the player's line stays
        self.assertIn("Second Princess of the Empire", after[-1]["content"])
        self.assertNotIn("Ashcombe,", after[-1]["content"])
        self.assertTrue(any(e.get("type") == "rolled_back" for e in events))
        prompt = "\n".join(m["content"] for m in llm.stream_calls[-1])
        self.assertIn("Rowena is the Second Princess of the Empire, not a Ashcombe", prompt)
        self.assertIn("Rewrite", prompt)
        st = s.conversations.get_state(cid)
        self.assertIn("Rowena is the Second Princess of the Empire, not a Ashcombe", st["corrections"])
        llm.reply = "Later."
        await collect(s.engine.send(cid, "I bow."))
        prompt = "\n".join(m["content"] for m in llm.stream_calls[-1])
        self.assertNotIn("Rewrite", prompt)  # the redo note is for one reply only; the fact stays
        self.assertIn("not a Ashcombe", prompt)

    async def test_correction_with_nothing_to_redo(self):
        s = make_services(FakeLLM())
        cid = new_game(s)
        events = await collect(s.engine.send(cid, "/correction Nothing yet"))
        self.assertTrue(any(e.get("type") == "error" for e in events))


if __name__ == "__main__":
    unittest.main()
