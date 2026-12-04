"""Pictures follow whoever the text shows talking, the player's gender is said each turn, and what a message
changes is decided before the reply is written."""
import unittest

from app import cardextras, portraits, scene
from tests.test_cardextras import play
from tests.test_core import FakeLLM, make_services, new_game


def npc(name, about=""):
    moods = [{"n": i, "label": lab, "url": f"/api/uploads/{name[:3]}{i}.png"} for i, lab in
             enumerate(["Standard", "Happy", "Sad", "Angry"], start=1)]
    return {"name": name, "description": about, "portraits": {"default": "/api/uploads/x.png", "moods": moods}}


CAST = [npc("Odile Marsh", "She is a girl; her laugh is loud, she says."),
        npc("Borin Hale", "He is a man; his men trust him, he says.")]


def pictures(story):
    text, meta, _ = portraits.process_reply(story, CAST, by_speaker=True)
    return text, list(meta.get("portraits") or {})


class Speakers(unittest.TestCase):
    def test_a_wrong_mark_gives_way_to_the_name_in_the_line(self):
        text, shown = pictures('[[show: Odile Marsh | Angry]]\n"Enough!" Borin roars at Odile.')
        self.assertEqual(shown, ["Borin Hale|Angry"])
        self.assertNotIn("show: Odile", text)

    def test_a_pronoun_means_the_last_one_of_that_gender_told_about(self):
        _, shown = pictures('Borin crosses the yard while Odile watches.\n\n'
                            '[[show: Odile Marsh | Standard]]\n"Enough!" he barks.')
        self.assertEqual(shown, ["Borin Hale|Standard"])

    def test_a_bare_line_belongs_to_whoever_was_just_told_about(self):
        _, shown = pictures('Odile smiles and steps closer.\n\n"You made it."')
        self.assertEqual(shown, ["Odile Marsh|Happy"])

    def test_the_mark_stays_where_the_text_does_not_tell(self):
        _, shown = pictures('[[show: Odile Marsh | Sad]]\n"I had hoped otherwise."')
        self.assertEqual(shown, ["Odile Marsh|Sad"])

    def test_somebody_spoken_to_is_not_the_speaker(self):
        _, shown = pictures('Turning to Odile, Borin shrugs. "Your call."')
        self.assertEqual(shown, ["Borin Hale|Standard"])

    def test_he_is_not_borrowed_for_somebody_without_a_name(self):
        _, shown = pictures('Borin waits by the door.\n\nOne of the younger recruits, a thin boy, edges closer.\n\n'
                            '"Is it true?" he asks.')
        self.assertEqual(shown, [])

    def test_marks_leave_the_story_the_model_reads(self):
        self.assertEqual(portraits.without_tags('Rain.\n\n[[show: Odile Marsh | Sad]]\n\n"Oh."'), 'Rain.\n\n"Oh."')


class PlayerLine(unittest.TestCase):
    def test_said_by_the_sheet_or_the_description(self):
        self.assertIn("she and her", scene.player_line({"player": {"description": "A tall woman from the coast."}}, "Ilse"))
        self.assertIn("he and him", scene.player_line({"player": {}, "card_status": {"Gender": "male"}}, "Dan"))

    def test_quiet_when_nothing_or_both_are_told(self):
        self.assertEqual(scene.player_line({"player": {"description": "A quiet scholar."}}, "Ilse"), "")
        self.assertEqual(scene.player_line({"player": {"description": "A girl raised by an old man."}}, "Ilse"), "")


RULE = {"field": "Mark", "start": "None", "turns": {
    "to": "Red|Blue", "day": 1, "player": ["i touch"], "near": ["stone"], "else": "Blue",
    "note": "The stone under {player}'s hand turns {value}: say so."}}


class DecidedFirst(unittest.TestCase):
    def setUp(self):
        self.llm = FakeLLM()
        self.s = make_services(self.llm)
        self.conv = new_game(self.s)
        conv = self.s.conversations.get(self.conv)
        scenario = {**conv["scenario"], "field_rules": [RULE]}
        self.s.db.execute("UPDATE conversations SET scenario_snapshot=? WHERE id=?",
                          (__import__("json").dumps(scenario), self.conv))
        state = self.s.conversations.get_state(self.conv)
        state["card_status"] = {"Mark": "None"}
        self.s.conversations.save_state(self.conv, state)

    def test_the_story_is_told_the_value_the_sheet_will_get(self):
        self.llm.reply = "The red stone glows under your fingers."
        play(self.s, self.conv, "I touch the stone.")
        prompt = self.llm.stream_calls[0][-1]["content"]
        self.assertRegex(prompt, r"turns Blue: say so\.\n\[End of GM notes\]")
        self.assertEqual(self.s.conversations.get_state(self.conv)["card_status"]["Mark"], "Blue")

    def test_nothing_is_decided_for_a_message_that_does_not_do_it(self):
        self.llm.reply = "The stone waits."
        play(self.s, self.conv, "I want to touch the stone.")
        self.assertNotIn("say so", self.llm.stream_calls[0][-1]["content"])
        self.assertEqual(self.s.conversations.get_state(self.conv)["card_status"]["Mark"], "None")

    def test_the_note_is_kept_with_the_card(self):
        kept = cardextras.normalize_field_rules([RULE])[0]["turns"]
        self.assertEqual(kept["note"], RULE["turns"]["note"])


if __name__ == "__main__":
    unittest.main()
