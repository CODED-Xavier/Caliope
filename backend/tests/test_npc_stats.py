"""A character's own attributes on the card: saved, read by the fight code, drafted by the AI, never in the fixed prompt."""
import unittest

from app import combat
from app.drafts import draft_npc_stats
from app.prompts import describe_npcs
from app.scenarios import normalize_scenario
from tests.test_core import FakeLLM

STATS = {"stats": [{"name": "Strength", "kind": "number", "min": 0, "max": 100},
                   {"name": "Aura", "kind": "ladder", "rungs": ["Beginner", "Expert", "Master"]}]}


class SaveTests(unittest.TestCase):
    def test_saved_as_text_and_empty_ones_dropped(self):
        data = normalize_scenario({"npcs": [{"name": "Garrick", "stats": {"Strength": 80, "Aura": " Master ", "Agility": ""}},
                                            {"name": "Pernille"}]})
        self.assertEqual(data["npcs"][0]["stats"], {"Strength": "80", "Aura": "Master"})
        self.assertNotIn("stats", data["npcs"][1])

    def test_not_in_the_character_profile(self):
        npc = {"name": "Garrick", "active": True, "description": "A veteran.", "appearance": {}, "personality": "",
               "speech_style": "", "notes": "", "stats": {"Strength": "80"}}
        self.assertNotIn("80", describe_npcs([npc]))


class FightTests(unittest.TestCase):
    def test_the_card_values_win_over_the_description(self):
        npcs = [{"name": "Garrick", "description": "Strength: 10. An Expert.", "personality": ""}]
        card = {"card_stats": STATS, "npcs": [{"name": "Garrick", "stats": {"Strength": "500", "Aura": "master", "Other": "1"}}]}
        got = combat._opponent_values(combat._stats(card), {}, npcs, "Garrick", card)
        self.assertEqual(got, {"Strength": "100", "Aura": "Master"})


class DraftTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_empty_ones_and_only_valid_values(self):
        llm = FakeLLM()
        llm.summary = '{"strength": 250, "Aura": "Expert", "Luck": 3}'
        card = {"name": "Academy", "card_stats": STATS}
        got = await draft_npc_stats(llm, card, {"name": "Garrick", "description": "A veteran."})
        self.assertEqual(got, {"Strength": "100", "Aura": "Expert"})
        self.assertIn("A veteran.", llm.chat_calls[-1][0][0]["content"])
        got = await draft_npc_stats(llm, card, {"name": "Garrick", "stats": {"Strength": "70"}})
        self.assertEqual(got, {"Aura": "Expert"})

    async def test_no_stats_or_a_bad_answer(self):
        with self.assertRaises(ValueError):
            await draft_npc_stats(FakeLLM(), {}, {"name": "Garrick"})
        with self.assertRaises(ValueError):
            await draft_npc_stats(FakeLLM(), {"card_stats": STATS}, {"name": "Garrick"})


if __name__ == "__main__":
    unittest.main()
