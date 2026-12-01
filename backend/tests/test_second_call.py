"""The second AI call runs only when it can change something, and the status block repeats nothing."""
import unittest

from app import prompts, signals

from tests.test_core import collect, make_services


def asked(user, reply, player="Ilse", fields=()):
    return signals.questions([(user, reply)], ["Vesna"], [], list(fields), player=player)


class Triggers(unittest.TestCase):
    def test_other_peoples_doings_are_not_your_sheet(self):
        got = asked("I wait.", "Students study magic while a boy is wounded. They learn fast.", fields=["Magic"])
        self.assertFalse(got & {"exp_events", "hp_change", "status_changes", "system_changes"}, got)

    def test_your_own_doings_are(self):
        self.assertIn("exp_events", asked("I study the old book.", "The pages are dry."))
        self.assertIn("hp_change", asked("I wait.", "The blade leaves a wound on your arm."))
        self.assertIn("hp_change", asked("I wait.", "Ilse is hurt."))

    def test_look_alike_words(self):
        self.assertNotIn("exp_events", asked("I am ready to meet the student.", "You are ready."))


class Status(unittest.TestCase):
    BLOCK = ("INFO\nLocation: ? | Time: Monday 08:00\nTier: expert | Affiliation: unknown\nSkills: ? | Condition: ?\n"
             "Stats:\n- Body: A [0/100]\nRelationships: Vesna (+4 neutral)")

    def test_what_other_blocks_say_and_unknowns_are_left_out(self):
        got = prompts.compact_status(self.BLOCK, relationships=True, clock=True)
        self.assertEqual(got, "INFO\nTier: expert\nStats:\n- Body: A [0/100]")

    def test_nothing_else_is_touched(self):
        got = prompts.compact_status(self.BLOCK, relationships=False, clock=False)
        self.assertIn("Relationships: Vesna", got)
        self.assertIn("Time: Monday 08:00", got)


class InTheGame(unittest.IsolatedAsyncioTestCase):
    async def calls(self, tracker, reply, user="I wait."):
        s = make_services()
        s.settings.update({"tracker_skip": True, "auto_summary": False})
        data = {"name": "T", "mode": "gm_world", "features": {"tracker": tracker}, "npcs": [{"name": "Vesna"}]}
        cid = s.conversations.create(s.scenarios.create(data))["id"]
        s.engine.llm.reply = reply
        await collect(s.engine.send(cid, user))
        return len(s.engine.llm.chat_calls)

    async def test_no_call_for_what_would_be_thrown_away(self):
        self.assertEqual(await self.calls("lite", "The blade leaves a wound on your arm."), 0)
        self.assertEqual(await self.calls("full", "The blade leaves a wound on your arm."), 1)


if __name__ == "__main__":
    unittest.main()
