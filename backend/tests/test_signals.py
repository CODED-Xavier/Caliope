"""Tests for skipping the tracker on quiet turns."""
import unittest

from app.signals import offer_names, questions, quiet_minutes
from tests.test_core import FakeLLM, collect, make_services, new_game


class SignalTests(unittest.TestCase):
    def test_questions(self):
        def ask(player, reply, known=(), **kw):
            return questions([(player, reply)], list(known), **kw)

        self.assertEqual(ask('"How was your day?"', 'Mira laughs. "Long, as always."', ["Mira"]), set())
        self.assertIn("relationship_changes", ask("I thank Mira.", "She smiles.", ["Mira"]))
        self.assertNotIn("relationship_changes", ask("I thank the gods.", "Silence.", ["Mira"]))  # nobody here
        self.assertIn("hp_change", ask("I wait.", "The arrow wounds you."))
        self.assertTrue({"character_notes", "memories"} <= ask("I promise.", "Good."))
        self.assertIn("exp_events", ask("Eu estudo o manual.", "As horas passam."))
        self.assertIn("resource_changes", ask("I wait.", "Your Mana drains.", resources=["Mana"]))
        self.assertIn("status_changes", ask("I wait.", "Your Affiliation changes.", fields=["Affiliation"]))
        self.assertIn("location", ask("I wait.", "You arrive at the docks."))
        self.assertEqual(quiet_minutes("a " * 10, "b " * 10), 2)
        self.assertEqual(quiet_minutes("a " * 400, "b " * 400), 15)

    def test_only_people_are_offered(self):
        self.assertEqual(offer_names('"Sit," Doran says. The Silver Road is long.', ["Mira"]), ["Doran"])
        self.assertEqual(offer_names("A woman called Ysolde waits.", []), ["Ysolde"])
        self.assertEqual(offer_names("Mira says nothing about the Academy.", ["Mira"]), [])


class EngineTests(unittest.IsolatedAsyncioTestCase):
    async def test_quiet_turns_skip_then_catch_up(self):
        llm = FakeLLM()
        s = make_services(llm)
        s.settings.update({"tracker_skip": True, "tracker_by_code": False})  # the AI reads memories itself
        cid = new_game(s, calendar={"enabled": True, "preset": "fantasy"})
        llm.reply = 'The old man nods slowly. "Sit, sit."'
        calls = len(llm.chat_calls)
        await collect(s.engine.send(cid, '"Good evening."'))
        self.assertEqual(len(llm.chat_calls), calls)  # skipped: no tracker call
        st = s.conversations.get_state(cid)
        self.assertEqual(st["untracked"], 1)
        self.assertGreaterEqual(st["clock"]["minutes"], 2)  # the clock still moves
        for line in ('"Yes."', '"No."'):
            await collect(s.engine.send(cid, line))
        self.assertEqual(len(llm.chat_calls), calls)
        await collect(s.engine.send(cid, '"Fine."'))  # the fourth quiet turn: the tracker catches up
        self.assertEqual(len(llm.chat_calls), calls + 1)
        prompt = llm.chat_calls[-1][0][1]["content"]
        self.assertIn("EXCHANGE 1", prompt)
        self.assertIn("EXCHANGE 4", prompt)
        self.assertEqual(s.conversations.get_state(cid)["untracked"], 0)

    async def test_signal_runs_at_once(self):
        llm = FakeLLM()
        s = make_services(llm)
        s.settings.update({"tracker_skip": True, "tracker_by_code": False})
        cid = new_game(s)
        llm.reply = "The merchant takes your gold and hands you the map."
        calls = len(llm.chat_calls)
        await collect(s.engine.send(cid, "I buy the map."))
        self.assertEqual(len(llm.chat_calls), calls + 1)


if __name__ == "__main__":
    unittest.main()
