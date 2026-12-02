"""Fewer tokens in the stable part: the portrait format lesson is only sent in a one-to-one chat, and the player's-words
rule is written once (in the closing "Always" block)."""
import unittest

from app import prompts
from app.portraits import process_reply
from app.state import new_state

from tests.test_core import make_services

PICS = {"default": "/api/uploads/mira.png", "moods": [{"n": 2, "label": "Happy", "url": "/api/uploads/mira2.png"}]}


def mira(main=False):
    return {"id": 1, "name": "Mira", "active": True, "met": True, "in_prompt": True, "relationship": 0, "description": "",
            "personality": "", "speech_style": "", "notes": "", "is_main": main, "portraits": PICS}


def prompt_for(mode, npcs):
    s = make_services()
    messages, _ = prompts.PromptBuilder().build(
        scenario={"name": "T", "mode": mode}, state=new_state({}, "Ilse"), npcs=npcs, summary="", memories=[], skills=[],
        history=[{"id": 1, "role": "user", "content": "I look around.", "meta": {}}], settings=s.settings.all(),
        player_name="Ilse")
    return "\n".join(m["content"] for m in messages)


class PortraitLessonTests(unittest.TestCase):
    def test_story_modes_do_not_send_the_format(self):
        for mode in ("gm_world", "gm_cast"):
            text = prompt_for(mode, [mira()])
            self.assertNotIn("[[show:", text)
            self.assertNotIn("## Portraits", text)
            self.assertIn("Never write image links or URLs", text)

    def test_one_to_one_chat_keeps_the_mood_line(self):
        text = prompt_for("character", [mira(main=True)])
        self.assertIn("[[show: Mira | Mood]]", text)

    def test_no_pictures_no_line_at_all(self):
        plain = {**mira(), "portraits": {"default": "", "moods": []}}
        self.assertNotIn("image links", prompt_for("gm_world", [plain]))

    def test_a_tag_the_model_writes_anyway_is_still_read(self):
        story, meta, _ = process_reply('[[show: Mira | Happy]]\nMira laughs. "Hello!"', [mira()])
        self.assertEqual(list(meta["portraits"]), ["Mira|Happy"])
        self.assertNotIn("[[show:", story.replace("[[show: Mira | Happy]]", ""))

    def test_an_untagged_reply_still_gets_its_picture(self):
        _, meta, _ = process_reply('Mira smiles. "Hello, Ilse," Mira says.', [mira()])
        self.assertIn("Mira", next(iter(meta["portraits"])))


class PlayerWordsRuleTests(unittest.TestCase):
    def test_the_rule_is_written_once(self):
        text = prompt_for("gm_world", [mira()])
        self.assertEqual(text.count("belongs to the player"), 1)
        self.assertNotIn("Never write the player's actions", text)
        self.assertIn("Never write Ilse's words, actions", text)


if __name__ == "__main__":
    unittest.main()
