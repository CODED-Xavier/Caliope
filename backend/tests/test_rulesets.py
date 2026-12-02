"""World Compendium rule sets: short rules saved once, ticked on cards, sent always / in fights / on trigger words."""
import unittest

from app.rulebooks import applies_now
from tests.test_core import FakeLLM, collect, make_services, new_game

SPECTRUMS = "STRENGTH: Power Parity > Outmatched > Overpowered. SPEED: Equal Footing > Outpaced."


class AppliesTests(unittest.TestCase):
    def test_when_a_rule_set_applies(self):
        self.assertTrue(applies_now("always", "", "we talk about tea"))
        self.assertTrue(applies_now("fights", "", "I draw my sword and attack her"))
        self.assertTrue(applies_now("fights", "", "Eu ataco com um golpe rápido"))
        self.assertFalse(applies_now("fights", "", "We share tea in the garden."))
        self.assertTrue(applies_now("fights", "", "We share tea.", fighting=True))
        self.assertTrue(applies_now("fights", "aura", "Her aura flares."))
        self.assertTrue(applies_now("words", "circle, mana", "a 3-Circle spell"))
        self.assertFalse(applies_now("words", "circle, mana", "a quiet evening"))

    def test_whole_words_with_their_endings(self):
        # words inside other words do not wake a fight rule set (they did: "battlefield", "sparkling", "powerful")
        for calm in ("A battlefield of banners hung in the hall.", "Sparkling lights, a powerful scent.", "Sparse crowds."):
            self.assertFalse(applies_now("fights", "", calm), calm)
        # but the usual endings still do
        for hot in ("She strikes first.", "I am sparring with Mira.", "They were attacking at dawn.", "Eu golpeio o boneco",
                    "Elas lutam bravamente", "Two spar in the yard", "a show of power"):
            self.assertTrue(applies_now("fights", "", hot), hot)
        self.assertTrue(applies_now("words", "overwhelm", "an overwhelming crowd"))
        self.assertFalse(applies_now("words", "mana", "Manage the manager"))


class GameTests(unittest.IsolatedAsyncioTestCase):
    async def test_a_fight_rule_set_reaches_the_aedo_only_in_fights(self):
        llm = FakeLLM()
        s = make_services(llm)
        rs = s.rulebooks.create_ruleset("Combat Spectrums", SPECTRUMS, "fights", "")
        self.assertEqual((rs["status"], rs["applies"]), ("ready", "fights"))
        always = s.rulebooks.create_ruleset("Tone", "Always describe the weather.", "always")
        cid = new_game(s, rulebooks=[rs["id"], always["id"]])
        await collect(s.engine.send(cid, "We drink tea and talk."))
        sent = "\n".join(m["content"] for m in llm.stream_calls[-1])
        self.assertNotIn("Power Parity", sent)
        self.assertIn("Always describe the weather.", sent)
        await collect(s.engine.send(cid, "I draw my sword and attack the bandit!"))
        sent = "\n".join(m["content"] for m in llm.stream_calls[-1])
        self.assertIn("## Rules in play right now", sent)
        self.assertIn("Power Parity", sent)

    async def test_the_narration_alone_does_not_wake_a_fight_rule_set(self):
        llm = FakeLLM()
        s = make_services(llm)
        rs = s.rulebooks.create_ruleset("Combat Spectrums", SPECTRUMS, "fights", "")
        cid = new_game(s, rulebooks=[rs["id"]])
        llm.reply = "Banners cover the battlefield murals, and a powerful perfume strikes the hall. Sparkling lights."
        await collect(s.engine.send(cid, "We drink tea and talk."))
        llm.reply = "Mira smiles."
        await collect(s.engine.send(cid, "I ask about the festival."))  # the last reply has fight-like words; this message has none
        sent = "\n".join(m["content"] for m in llm.stream_calls[-1])
        self.assertNotIn("Power Parity", sent)
        await collect(s.engine.send(cid, "I attack the bandit!"))
        self.assertIn("Power Parity", "\n".join(m["content"] for m in llm.stream_calls[-1]))

    async def test_a_fight_that_is_on_keeps_its_rules_on_calm_messages(self):
        llm = FakeLLM()
        s = make_services(llm)
        rs = s.rulebooks.create_ruleset("Combat Spectrums", SPECTRUMS, "fights", "")
        cid = new_game(s, rulebooks=[rs["id"]])
        state = s.conversations.get_state(cid)
        state["fight"] = {"active": True}
        s.conversations.save_state(cid, state)
        await collect(s.engine.send(cid, "I take a breath."))
        self.assertIn("Power Parity", "\n".join(m["content"] for m in llm.stream_calls[-1]))

    async def test_a_card_can_turn_the_fight_rule_text_off(self):
        from app.cards import normalize_features
        self.assertEqual(normalize_features({"rules_in_play": "off", "x": 1}), {"rules_in_play": "off"})
        self.assertEqual(normalize_features({"rules_in_play": "on"}), {})
        llm = FakeLLM()
        s = make_services(llm)
        rs = s.rulebooks.create_ruleset("Combat Spectrums", SPECTRUMS, "fights", "")
        tone = s.rulebooks.create_ruleset("Tone", "Always describe the weather.", "always")
        s.rulebooks.update(rs["id"], fight_exp={"kinds": {"spar": [10, 15]}, "stats": ["Body"]})
        off = new_game(s, rulebooks=[rs["id"], tone["id"]], features={"rules_in_play": "off"})
        await collect(s.engine.send(off, "I draw my sword and attack the bandit!"))
        sent = "\n".join(m["content"] for m in llm.stream_calls[-1])
        self.assertNotIn("Power Parity", sent)                 # the situational text stays out of the prompt
        self.assertNotIn("Rules in play right now", sent)
        self.assertIn("Always describe the weather.", sent)    # the always-on rule sets are not touched
        self.assertTrue(s.rulebooks.fight_rules([rs["id"]]))   # and the Fight EXP configuration stays
        on = new_game(s, rulebooks=[rs["id"], tone["id"]])
        await collect(s.engine.send(on, "I draw my sword and attack the bandit!"))
        self.assertIn("Power Parity", "\n".join(m["content"] for m in llm.stream_calls[-1]))

    def test_editing_when_it_applies(self):
        s = make_services()
        rs = s.rulebooks.create_ruleset("Magic", "Circles cost mana.", "always")
        got = s.rulebooks.update(rs["id"], applies="words", trigger_words="circle, mana,  circle ")
        self.assertEqual((got["applies"], got["trigger_words"]), ("words", "circle, mana"))
        self.assertEqual(s.rulebooks.update(rs["id"], applies="nonsense")["applies"], "words")


if __name__ == "__main__":
    unittest.main()
