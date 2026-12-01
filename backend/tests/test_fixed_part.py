"""The technique rules and the card's fight reminders are sent only when a fight or a power is in play."""
import unittest

from app.prompts import power_in_play, split_reminders

REMINDERS = """[RULES:
1. CAST: every named character keeps their gender.
2. EXP & OVERRIDE: fight EXP is counted by the app.
   - OVERRIDE: grant the evolution at once.
3. PACING: never decide for the player.
4. POWER: the world reacts to power. In fights, judge the gap."""


def said(*texts):
    return [{"role": "user", "content": t} for t in texts]


class Reminders(unittest.TestCase):
    def test_only_the_item_labelled_for_fights_waits(self):
        always, now = split_reminders(REMINDERS)
        self.assertIn("1. CAST", always)
        self.assertIn("4. POWER", always)  # it mentions fights, but its subject is the world
        self.assertNotIn("EXP", always)
        self.assertIn("grant the evolution", now)  # the sub-lines go with their item

    def test_text_without_a_list_stays_whole(self):
        self.assertEqual(split_reminders("Fight scenes are bloody."), ("Fight scenes are bloody.", ""))
        self.assertEqual(split_reminders(""), ("", ""))


class InPlayNow(unittest.TestCase):
    def test_talk_is_not_a_fight(self):
        self.assertFalse(power_in_play({}, said("I wave and sit down.", "**[Sunniva]:** hello")[:1]))

    def test_an_attack_magic_a_technique_or_a_fight(self):
        for text in ("I attack the dummy.", "I cast a small light.", "I use [Crimson Fang].", "Something awakens in me."):
            self.assertTrue(power_in_play({}, said(text)), text)
        self.assertTrue(power_in_play({}, said("I attack him.", "I keep going.")))  # the message before counts
        self.assertTrue(power_in_play({"fight": {"active": True}}, said("I wait.")))


class InThePrompt(unittest.IsolatedAsyncioTestCase):
    async def test_the_rules_come_with_the_fight(self):
        from tests.test_core import collect, make_services, new_game
        s = make_services()
        cid = new_game(s, kind="roleplay", information={"post_history": REMINDERS})
        for text, there in (("I wave.", False), ("I attack the dummy.", True)):
            await collect(s.engine.send(cid, text))
            system, last = s.llm.stream_calls[-1][0]["content"], s.llm.stream_calls[-1][-1]["content"]
            self.assertNotIn("Named techniques and spells", system)
            self.assertIn("PACING", system)
            self.assertEqual("Named techniques and spells" in last, there, text)
            self.assertEqual("grant the evolution" in last, there, text)


if __name__ == "__main__":
    unittest.main()
