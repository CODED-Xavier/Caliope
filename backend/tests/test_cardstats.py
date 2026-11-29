"""Card stats (M6 piece 1): cleaning, reading them from the card's text, and the AI filling only what is empty."""
import json
import unittest

from app import cardstats
from app.cardio import export_card, parse_card

POST = """INFO
Attributes (1-10): Magic [1-10] | Martial [1-10]
Stats (D- to SSS+ | 100 EXP/Sub-Grade):
- Body: [Grade] [[X]/100]
- Mana: [Grade] [[X]/100]
Combat Log: Battles Today: [N]"""
DESC = ("Aura (Martial): Beginner > Expert (Low, Mid) > Master (Apex); high tiers show Sword Aura. "
        "Magic (External Mana): 1- to 9-Circle; 7+ are Archmages.")


def by_name(data):
    return {s["name"]: s for s in data["stats"]}


class CleanTests(unittest.TestCase):
    def test_bad_data_is_made_safe(self):
        self.assertEqual(cardstats.normalize("x"), {})
        self.assertEqual(cardstats.normalize({"stats": [{"name": ""}, 3]}), {})
        got = cardstats.normalize({"stats": [
            {"name": "Bond", "min": "0", "max": "100", "default": "500", "unit": "%", "color": "red", "icon": "nope",
             "levels": [{"name": "Unbonded", "from": 0, "to": 25, "prompt": "No mark.", "unlocks": "Spark"}, {"name": ""}]},
            {"name": "bond"}, {"name": "Mana", "kind": "ladder", "rungs": "D-, D, D+", "default": "Z", "per_tier": "1-Circle=D, x"}],
            "zero_rules": [{"stat": "Bond", "set": "Mana", "value": "20", "lock": "Bond, Ghost"}, {"stat": "Ghost", "set": "Mana"}]})
        bond, mana = got["stats"]
        self.assertEqual((bond["default"], bond["color"], bond["icon"], len(bond["levels"])), (100, "", "", 1))
        self.assertEqual(bond["change"], {"small": 2, "medium": 5, "big": 10})
        self.assertEqual((mana["rungs"], mana["default"], mana["per_tier"]), (["D-", "D", "D+"], "D-", {"1-Circle": "D"}))
        self.assertEqual(got["zero_rules"], [{"stat": "Bond", "set": "Mana", "value": 20, "lock": ["Bond"]}])
        self.assertEqual(cardstats.normalize(got), got)  # cleaning twice changes nothing

    def test_at_most_30(self):
        self.assertEqual(len(cardstats.normalize({"stats": [{"name": f"S{i}"} for i in range(50)]})["stats"]), 30)


class ReadTests(unittest.TestCase):
    def test_clear_patterns_are_read(self):
        got = by_name(cardstats.read([DESC, POST]))
        self.assertEqual((got["Magic"]["kind"], got["Magic"]["min"], got["Magic"]["max"]), ("number", 1, 10))
        self.assertEqual(got["Body"]["rungs"][:3], ["D-", "D", "D+"])
        self.assertEqual(got["Body"]["rungs"][-1], "SSS+")
        self.assertEqual(got["Aura"]["rungs"], ["Beginner", "Expert (Low)", "Expert (Mid)", "Master (Apex)"])
        self.assertEqual(got["Magic tier"]["rungs"][0], "1-Circle")  # "Magic" is already the talent
        self.assertEqual(len(got["Magic tier"]["rungs"]), 9)

    def test_a_card_without_levels_stays_empty(self):
        self.assertEqual(cardstats.read(["Mira keeps a tavern. Prices: ale > wine. She is 30."]), {})

    def test_import_and_export_keep_them(self):
        card = {"name": "X", "description": DESC, "post_history_instructions": POST, "first_mes": "Hi"}
        scenario = parse_card(card)["scenario"]
        self.assertIn("Body", by_name(scenario["card_stats"]))
        self.assertEqual(parse_card(export_card(scenario))["scenario"]["card_stats"], scenario["card_stats"])
        self.assertEqual(scenario.get("systems"), {})  # play code does not see them


class FillTests(unittest.IsolatedAsyncioTestCase):
    class Model:
        def __init__(self, *answers):
            self.answers, self.calls = list(answers), 0

        async def chat(self, messages, **kw):
            self.calls += 1
            return json.dumps(self.answers.pop(0) if self.answers else {})

    async def test_only_empty_boxes_are_written(self):
        have = cardstats.normalize({"stats": [{"name": "Bond", "description": "Mine."}]})
        model = self.Model({"stats": [{"name": "Bond", "description": "Theirs.", "levels": [{"name": "Low", "from": 0, "to": 50}]},
                                      {"name": "Invented", "description": "No."}]})
        got = await cardstats.fill(model, "text", have)
        self.assertEqual([s["name"] for s in got["stats"]], ["Bond"])
        self.assertEqual((got["stats"][0]["description"], got["stats"][0]["levels"][0]["name"]), ("Mine.", "Low"))

    async def test_a_loosely_written_card_gets_a_list_first(self):
        model = self.Model({"stats": [{"name": "Bond", "kind": "number", "min": 0, "max": 100}]},
                           {"stats": [{"name": "Bond", "description": "Grows with trust."}]})
        got = await cardstats.fill(model, "text", {})
        self.assertEqual((got["stats"][0]["max"], got["stats"][0]["description"], model.calls), (100, "Grows with trust.", 2))

    async def test_nonsense_from_the_model_changes_nothing(self):
        have = cardstats.normalize({"stats": [{"name": "Bond"}]})

        class Broken:
            async def chat(self, messages, **kw):
                return "I cannot"

        self.assertEqual(await cardstats.fill(Broken(), "text", have), have)


if __name__ == "__main__":
    unittest.main()
