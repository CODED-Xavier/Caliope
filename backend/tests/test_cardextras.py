"""The things a card may add: "/" commands, endings, per-start values and guide, a cover, mood-named pictures."""
import asyncio
import tempfile
import unittest
from pathlib import Path

from app import cardextras, cardpics, levels, statusbook
from app.scenarios import normalize_scenario
from tests.test_core import FakeLLM, make_services

SHEET = "- Dragon: [Colour, or Unbonded]\n- Strength (STR): [0-100]"
CARD = {
    "name": "Test card", "mode": "gm_world", "kind": "roleplay", "sheet_template": SHEET,
    "opening_message": "The hall is quiet.",
    "default_start": {"name": "Day one", "guide": "Answer {{user}}.", "suggestions": ["One", "Two"],
                      "values": {"Dragon": "Unbonded", "Strength (STR)": "15"}},
    "starts": [{"name": "Later", "opening": "Dawn.", "values": {"Strength (STR)": "35"}}],
    "commands": [{"name": "/status", "description": "Sheet", "prompt": "[OOC: Show {{user}}'s sheet.]"},
                 {"name": "spar", "prompt": "{{user}} asks for a duel."},
                 {"name": "/roll", "prompt": "taken by the app"}],
    "endings": [{"name": "Fall", "condition": "{{user}} died.", "from_turn": 5, "epilogue": "{{user}} is gone.",
                 "rarity": "SR", "needs": [{"field": "Dragon", "is": "Unbonded"}]},
                {"name": "Peak", "condition": "x", "from_turn": 5, "needs": [{"field": "Strength (STR)", "min": 85}]}],
    "cover": "/api/cardpics/1/_cover/1.webp",
}


def play(services, conv_id, text):
    async def run():
        return [e async for e in services.engine.send(conv_id, text)]
    return asyncio.run(run())


class Normalizing(unittest.TestCase):
    def test_kept_by_the_card_and_cleaned(self):
        data = normalize_scenario(CARD)
        self.assertEqual([c["name"] for c in data["commands"]], ["/status", "/spar"])
        self.assertEqual(data["default_start"]["suggestions"], ["One", "Two"])
        self.assertEqual(data["starts"][0]["values"], {"Strength (STR)": "35"})
        self.assertEqual(data["endings"][0]["rarity"], "SR")
        self.assertEqual(normalize_scenario(data)["endings"], data["endings"])
        self.assertEqual(data["cover"], CARD["cover"])
        self.assertEqual(normalize_scenario({"cover": "javascript:alert(1)"})["cover"], "")

    def test_commands(self):
        data = normalize_scenario(CARD)
        self.assertEqual(cardextras.command(data, "/status", "Ada"), ("/Show Ada's sheet.", "/status"))
        self.assertEqual(cardextras.command(data, "/SPAR with Kai", "Ada")[0], "Ada asks for a duel.\nwith Kai")
        self.assertIsNone(cardextras.command(data, "/unknown", "Ada"))
        self.assertIsNone(cardextras.command(data, "/roll 1d20", "Ada"))

    def test_endings_are_looked_at_only_when_code_allows(self):
        data = normalize_scenario(CARD)
        sheet = {"card_status": {"Dragon": "Unbonded", "Strength (STR)": "90"}}
        self.assertEqual(cardextras.eligible(data, sheet, 4), [])
        self.assertEqual([e["name"] for e in cardextras.eligible(data, sheet, 5)], ["Fall", "Peak"])
        bonded = {"card_status": {"Dragon": "Red", "Strength (STR)": "40"}}
        self.assertEqual(cardextras.eligible(data, bonded, 10), [])

    def test_cues_and_affinity_are_checked_by_code(self):
        data = normalize_scenario({"endings": [{"name": "Love", "condition": "x", "from_turn": 5, "affinity": 70,
                                                "cues": ["love", "kiss"]}]})
        near = [{"relationship": 80}]
        self.assertEqual(cardextras.eligible(data, {}, 5, [{"relationship": 10}], "A kiss."), [])
        self.assertEqual(cardextras.eligible(data, {}, 5, near, "You eat stew."), [])
        self.assertEqual(len(cardextras.eligible(data, {}, 5, near, "She says she loves you.")), 1)

    def test_a_yes_needs_a_real_quote(self):
        story = "Narrator: Your fingers slip and you die on the rocks below."
        yes = '{"evidence": "you die on the rocks below", "happened": true}'
        self.assertTrue(cardextras.judged("```json\n" + yes + "\n```", story))
        self.assertFalse(cardextras.judged('{"evidence": "the dragon kisses the moon", "happened": true}', story))
        self.assertFalse(cardextras.judged('{"evidence": "you die on the rocks below", "happened": false}', story))
        self.assertFalse(cardextras.judged("no idea", story))


class InGame(unittest.TestCase):
    def setUp(self):
        self.llm = FakeLLM()
        self.s = make_services(self.llm)
        self.card = self.s.scenarios.create(dict(CARD))

    def new(self, start=""):
        return self.s.conversations.create(self.card, player_name="Ada", start=start)["id"]

    def test_each_start_has_its_own_values(self):
        self.assertEqual(self.s.conversations.get_state(self.new())["card_status"],
                         {"Dragon": "Unbonded", "Strength (STR)": "15"})
        self.assertEqual(self.s.conversations.get_state(self.new("later"))["card_status"]["Strength (STR)"], "35")
        form = statusbook.start_sheet(self.card["data"], "later")
        values = {f["key"]: f["value"] for g in form["groups"] for f in g["fields"]}
        self.assertEqual(values["Strength (STR)"], "35")

    def test_a_command_sends_the_cards_prompt(self):
        conv = self.new()
        play(self.s, conv, "/spar")
        mine = [m for m in self.s.conversations.list_messages(conv) if m["role"] == "user"][-1]
        self.assertEqual(mine["content"], "Ada asks for a duel.")
        self.assertEqual(mine["meta"]["command"], "/spar")

    def test_an_ooc_command_stays_outside_the_story(self):
        conv = self.new()
        play(self.s, conv, "/status")
        mine = [m for m in self.s.conversations.list_messages(conv) if m["role"] == "user"][-1]
        self.assertEqual((mine["content"], mine["meta"].get("command")), ("/Show Ada's sheet.", "/status"))

    def test_the_ending_arrives_on_the_fifth_turn(self):
        self.llm.analysis = {"evidence": "I walk further along the road", "happened": True}
        conv = self.new()
        for turn in range(1, 6):
            play(self.s, conv, f"I walk further along the road, step {turn}.")
            last = self.s.conversations.list_messages(conv)[-1]
            self.assertEqual("ending" in last["meta"], turn == 5, turn)
        self.assertEqual(last["meta"]["ending"]["epilogue"], "Ada is gone.")


class Stats(unittest.TestCase):
    def test_only_the_stats_the_player_touched_are_asked_about(self):
        stats = [{"name": "Strength (STR)",
                  "description": "Increases when {{user}} trains melee combat, wins sparring duels, or drills."},
                 {"name": "Bond", "description": "Increases when {{user}} treats dragons as equals."}]

        def asked(mine, reply="Fine."):
            return [s["name"] for s in levels.concerned(stats, [(mine, reply)], "Ada")]

        self.assertEqual(asked("I check my STR."), ["Strength (STR)"])
        self.assertEqual(asked("I go sparring."), ["Strength (STR)"])
        self.assertEqual(asked("A dragon is my equal."), ["Bond"])
        self.assertEqual(asked("I drink tea.", "Recruits are sparring and dueling dragons."), [])


class Pictures(unittest.TestCase):
    def test_pictures_named_by_mood(self):
        png = b"\x89PNG\r\n\x1a\n" + b"0" * 32
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "Lia"
            folder.mkdir()
            for name in ("Lia 2", "happy", "Sad", "angry", "desgusted", "blushing"):
                (folder / f"{name}.png").write_bytes(png)
            found = cardpics.scan(tmp, ["Lia"])
            self.assertEqual(found["characters"][0]["moods"], [1, 2, 3, 4, 5, 6])
            self.assertTrue(found["characters"][0]["files"][1].endswith("Lia 2.png"))


if __name__ == "__main__":
    unittest.main()
