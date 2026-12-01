"""Family ties are data: only the scene's ties are sent, invented ones are flagged, and the player's lines are cut."""
import unittest

from app import canon
from app.scenarios import normalize_scenario
from app.util import estimate_tokens
from tests.test_core import FakeLLM, collect, make_services, new_game

TABLE = """Anna Vale + Isa Vale: sisters, Anna is the eldest
Sunniva + Duke Vale: Sunniva is the Duke's adopted daughter
Dara + Nim: classmates, no family tie"""
NAMES = ["Anna Vale", "Isa Vale", "Maren Cald", "Odile Cald", "Headmaster Agnes", "Sunniva", "Dara", "Nim"]


class SectionTests(unittest.TestCase):
    def test_only_ties_of_people_in_the_scene_are_sent(self):
        text = canon.section(TABLE, NAMES, ["Anna walks into the hall."])
        self.assertIn("Anna Vale + Isa Vale: sisters", text)
        self.assertNotIn("Sunniva", text)
        self.assertNotIn("Cald", text)
        self.assertIn("not listed", text)
        self.assertLessEqual(estimate_tokens(text), 150)

    def test_a_shared_surname_without_a_line_is_declared_unrelated(self):
        text = canon.section(TABLE, NAMES, ["Maren Cald waves at you."])
        self.assertIn("Maren Cald + Odile Cald: no family tie", text)

    def test_nothing_without_a_table(self):
        self.assertEqual(canon.section("", NAMES, ["Anna"]), "")

    def test_a_long_table_stays_within_the_limit(self):
        table = "\n".join(f"Anna Vale + Person{i}: cousins by a very long and winding road" for i in range(60))
        self.assertLessEqual(estimate_tokens(canon.section(table, NAMES, ["Anna"])), 150)

    def test_the_card_keeps_the_table(self):
        self.assertEqual(normalize_scenario({"name": "x", "relations": TABLE})["relations"], TABLE)


class CheckTests(unittest.TestCase):
    def flags(self, reply):
        return canon.invented_ties(reply, TABLE, NAMES)

    def test_invented_ties_are_flagged(self):
        for reply in ("Agnes is Maren's older sister.",
                      "Maren and Odile are sisters, you hear.",
                      "That is Odile Cald, Maren's cousin.",
                      "Headmaster Agnes, the mother of Dara, nods.",
                      "A Agnes é irmã de Maren."):
            self.assertTrue(self.flags(reply), reply)

    def test_ties_in_the_table_and_plain_talk_pass(self):
        for reply in ("Anna is Isa's older sister.",
                      "Anna and Isa are sisters.",
                      "Isa, Anna's sister, smiles.",
                      "Maren is not Odile's sister.",
                      "Maren misses her sister while Odile reads.",
                      "Dara and Nim are friends. My brother would laugh."):
            self.assertEqual(self.flags(reply), [], reply)


class PlayerSpeechTests(unittest.TestCase):
    def test_lines_that_speak_for_the_player_are_cut(self):
        reply = 'Nim grins.\n\n**Ilse Vance:** "Sure, I will."\n\nIlse says, "Lead the way."\n\nNim: "Come on, Ilse!"'
        self.assertEqual(canon.cut_player_speech(reply, "Ilse Vance"), 'Nim grins.\n\nNim: "Come on, Ilse!"')

    def test_a_reply_that_is_only_player_lines_is_left_alone(self):
        self.assertEqual(canon.cut_player_speech("Ilse: hi", "Ilse"), "Ilse: hi")

    def test_no_player_name_changes_nothing(self):
        self.assertEqual(canon.cut_player_speech("Player says hi", ""), "Player says hi")


class DeskTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_fix_saves_a_fact(self):
        llm = FakeLLM()
        s = make_services(llm)
        cid = new_game(s, information={"description": "Anna and Isa Vale are sisters."})
        llm.reply = "Dara is Dara Bright.\nFACT: Dara is called Dara Bright"
        await collect(s.engine.send(cid, "/who is Dara?"))
        self.assertFalse(s.conversations.get_state(cid).get("corrections"))
        self.assertIn("Anna and Isa Vale are sisters.", llm.stream_calls[-1][0]["content"])  # the desk reads the card
        await collect(s.engine.send(cid, "/Dara is called Dara Bright"))
        self.assertFalse(s.conversations.get_state(cid).get("corrections"))
        self.assertNotIn("FACT:", s.conversations.list_messages(cid)[-1]["content"])
        await collect(s.engine.send(cid, "/fix Dara is called Dara Bright"))
        self.assertEqual(s.conversations.get_state(cid)["corrections"], ["Dara is called Dara Bright"])


if __name__ == "__main__":
    unittest.main()
