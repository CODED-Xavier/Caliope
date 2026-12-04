"""The things a card may add: "/" commands, endings, per-start values and guide, a cover, mood-named pictures."""
import asyncio
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from app import backups, canon, cardextras, cardpics, cardstats, levels, statusbook
from app.scenarios import normalize_scenario
from app.state import normalize_state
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


class CodeNotModel(unittest.TestCase):
    CARD = {**CARD, "sheet_template": "Dragon: [Colour]\nMagic: [0-100]", "default_start": {}, "starts": [],
            "commands": [{"name": "/sheet", "answer": "{sheet}\n[if Magic: >=30]\nSpells for {{user}}.\n[else]\nOnly a spark.\n[end]"}],
            "field_rules": [{"field": "Dragon", "start": "Unbonded", "cues": ["mark"], "min": {"Magic": 30}}],
            "lorebook": {"entries": [{"keys": ["magic"], "constant": True,
                                      "content": "Magic.\n[if Dragon: Gold]\nFire.\n[end]\n[if Dragon: Blue]\nStorm.\n[end]"}]},
            "features": {"dice": False}}

    def setUp(self):
        self.llm = FakeLLM()
        self.s = make_services(self.llm)
        self.card = self.s.scenarios.create(dict(self.CARD))
        self.conv = self.s.conversations.create(self.card, player_name="Ada", setup="app",
                                                card_status={"Dragon": "Unbonded", "Magic": "5"})["id"]

    def test_the_app_answers_without_the_model(self):
        play(self.s, self.conv, "/sheet")
        last = self.s.conversations.list_messages(self.conv)[-1]
        self.assertIn("Dragon: Unbonded", last["content"])
        self.assertIn("Only a spark.", last["content"])
        self.assertEqual((self.llm.stream_calls, last["meta"]["app"]), ([], True))

    def test_the_model_only_reads_what_applies(self):
        card = self.s.conversations.get(self.conv)["scenario"]
        seen = cardextras.for_sheet(card, {"card_status": {"Dragon": "Gold"}})["lorebook"]["entries"][0]["content"]
        self.assertEqual(seen, "Magic.\nFire.")
        play(self.s, self.conv, "I look around.")
        system = self.llm.stream_calls[-1][0]["content"]
        self.assertNotIn("which roll to make", system)

    def test_a_field_that_changes_once(self):
        card, state = self.s.conversations.get(self.conv)["scenario"], self.s.conversations.get_state(self.conv)
        self.assertEqual(cardextras.not_asked(card, state, [("I walk.", "Ok.")]), {"Dragon"})
        self.assertEqual(cardextras.not_asked(card, state, [("I wait.", "A mark glows.")]), set())
        state["card_status"]["Dragon"] = "Gold"
        cardstats.enforce(card, state)
        self.assertEqual(state["card_status"]["Magic"], "30")
        self.assertEqual(cardextras.not_asked(card, state, [("I wait.", "A mark glows.")]), {"Dragon"})


class TurnedByTheApp(unittest.TestCase):
    CARD = {**CodeNotModel.CARD, "calendar": {"enabled": True, "preset": "earth"},
            "field_rules": [{"field": "Dragon", "start": "Unbonded", "min": {"Magic": 30},
                             "turns": {"to": "Bonded", "day": 3, "words": ["now bonded"]}}]}

    def setUp(self):
        self.llm = FakeLLM()
        self.s = make_services(self.llm)
        self.card = self.s.scenarios.create(dict(self.CARD))
        self.conv = self.s.conversations.create(self.card, player_name="Ada", setup="app",
                                                card_status={"Dragon": "Unbonded", "Magic": "5"})["id"]

    def sheet(self):
        return self.s.conversations.get_state(self.conv)["card_status"]

    def say(self, text, reply):
        self.llm.reply = reply
        play(self.s, self.conv, text)

    def test_only_on_its_day_and_only_when_told(self):
        self.say("I wait.", "You are now bonded, says a drunk.")
        self.assertEqual(self.sheet()["Dragon"], "Unbonded")  # day 1: the words are not enough
        self.say("/wait 2 days", "The arena opens.")
        self.assertEqual(self.sheet()["Dragon"], "Unbonded")  # day 3, still untold
        self.say("I reach out.", "The unbonded watch. You are now bonded.")
        self.assertEqual((self.sheet()["Dragon"], self.sheet()["Magic"]), ("Bonded", "30"))

    def test_forced_once_the_day_is_over_and_never_asked_of_the_model(self):
        card, state = self.s.conversations.get(self.conv)["scenario"], self.s.conversations.get_state(self.conv)
        self.assertEqual(cardextras.not_asked(card, state, [("I wait.", "now bonded")]), {"Dragon"})
        self.say("/wait 3 days", "Time passes.")
        self.assertEqual((self.sheet()["Dragon"], self.sheet()["Magic"]), ("Bonded", "30"))


class TurnedByThePlayer(unittest.TestCase):
    CARD = {**TurnedByTheApp.CARD,
            "field_rules": [{"field": "Dragon", "start": "Unbonded",
                             "turns": {"to": "Red|Gold", "day": 3, "words": ["now bonded"], "near": ["scale", "dragon"],
                                       "player": ["i touch", "i place my hand on"], "else": "Red"}}]}

    def does(self, said, reply="It waits.", day=3):
        card = dict(self.CARD)
        turns = cardextras.normalize_field_rules(card["field_rules"])[0]["turns"]
        state = {"card_status": {"Dragon": "Unbonded"}, "clock": {"seed": 0}}
        with unittest.mock.patch.object(cardextras, "day_number", return_value=day):
            cardextras.turn_fields(card, state, reply, said=said)
        self.assertEqual(turns["player"], ["i touch", "i place my hand on"])
        return state["card_status"]["Dragon"]

    def test_what_the_player_does_on_the_day(self):
        self.assertEqual(self.does("I touch the dragon's warm scales.", "Her gold scales burn."), "Gold")
        self.assertEqual(self.does('I place my hand on her scales. "Hello," I say.'), "Red")

    def test_not_a_wish_a_no_a_question_a_speech_or_another_day(self):
        for said in ("I will not touch the dragon. I touch nothing.", "I want to say that I touch the dragon.",
                     "Before I touch the dragon, I breathe.", '"I touch the dragon," she mimics.',
                     "What if I touch the dragon?", "I touch the crystal.", "Não, I touch the dragon never."):
            self.assertEqual(self.does(said), "Unbonded", said)
        self.assertEqual(self.does("I touch the dragon.", day=2), "Unbonded")


class ValueToldByTheReply(unittest.TestCase):
    TURNS = {"to": "Red|Blue|Gold", "near": ["scale", "dragon"], "else": "Red|Blue", "day": 1, "words": []}

    def test_the_one_next_to_a_near_word_wins(self):
        self.assertEqual(cardextras._value(self.TURNS, ["red banners fly. her gold scales shine."], 0), "Gold")
        self.assertEqual(cardextras._value(self.TURNS, ["", "a dragon of deep blue lands."], 0), "Blue")

    def test_otherwise_one_of_the_spare_ones(self):
        self.assertEqual(cardextras._value(self.TURNS, ["gold coins."], 3), "Blue")


class SecretsByRelationship(unittest.TestCase):
    CARD = {"lorebook": {"entries": [{"keys": ["odile"], "content": """Odile Vale keeps to herself.
[if rel Odile: >=50]
She lost a ship.
[end]
[if rel Odile Vale: >=80]
She sank it.
[end]"""}]}}

    def seen(self, value):
        npcs = [{"name": "Odile Vale", "relationship": value}]
        return cardextras.for_sheet(self.CARD, {}, npcs)["lorebook"]["entries"][0]["content"]

    def test_a_secret_waits_for_its_level(self):
        self.assertEqual(self.seen(49), "Odile Vale keeps to herself.")
        self.assertEqual(self.seen(-60), "Odile Vale keeps to herself.")
        self.assertEqual(self.seen(50).splitlines(), ["Odile Vale keeps to herself.", "She lost a ship."])
        self.assertIn("She sank it.", self.seen(80))

    def test_without_the_characters_nothing_opens(self):
        content = cardextras.for_sheet(self.CARD, {})["lorebook"]["entries"][0]["content"]
        self.assertEqual(content, "Odile Vale keeps to herself.")


class SecretsInAGame(unittest.TestCase):
    CARD = {"name": "Harbour", "mode": "gm_cast", "kind": "roleplay", "npcs": [{"name": "Odile Vale"}],
            "lorebook": {"entries": [{"keys": ["odile"], "constant": True, "content": """Odile keeps to herself.
[if rel Odile: >=50]
She lost a ship.
[end]"""}]}}

    def test_the_story_gets_the_secret_only_at_its_level(self):
        llm = FakeLLM()
        s = make_services(llm)
        conv = s.conversations.create(s.scenarios.create(dict(self.CARD)), player_name="Ada", setup="app")["id"]
        sent = lambda: " ".join(m["content"] for m in llm.stream_calls[-1])
        play(s, conv, "I greet Odile.")
        self.assertNotIn("lost a ship", sent())
        s.conversations.update_npc(s.conversations.list_npcs(conv)[0]["id"], relationship=60)
        play(s, conv, "I sit with Odile.")
        self.assertIn("lost a ship", sent())


class Audit(unittest.TestCase):
    CARD = {**CodeNotModel.CARD, "commands": [{"name": "/sheet", "answer": "{sheet}"},
                                              {"name": "/board", "prompt": "[OOC: Present the missions.]"}]}

    def setUp(self):
        self.llm = FakeLLM()
        self.s = make_services(self.llm)
        self.card = self.s.scenarios.create(dict(self.CARD))
        self.conv = self.s.conversations.create(self.card, player_name="Ada", setup="app",
                                                card_status={"Dragon": "Gold", "Magic": "40"})["id"]

    def run_events(self, gen):
        async def go():
            return [e async for e in gen]
        return asyncio.run(go())

    def test_the_apps_own_answer_is_never_rewritten_by_the_model(self):
        play(self.s, self.conv, "/sheet")
        self.run_events(self.s.engine.regenerate(self.conv))
        mine = [m for m in self.s.conversations.list_messages(self.conv) if m["role"] == "user"][-1]
        self.run_events(self.s.engine.resend(self.conv, mine["id"], "/sheet"))
        messages = self.s.conversations.list_messages(self.conv)
        self.assertEqual([m["role"] for m in messages], ["assistant", "user", "assistant"])
        self.assertTrue(messages[-1]["meta"]["app"])
        self.assertEqual(self.llm.stream_calls, [])

    def test_a_card_command_outside_the_story_may_answer_in_full(self):
        play(self.s, self.conv, "/board")
        ask = self.llm.stream_calls[-1][-1]["content"]
        self.assertIn("Follow this instruction completely", ask)
        self.assertNotIn("one to four sentences", ask)

    def test_restart_keeps_the_sheet_and_an_edit_keeps_the_daily_log(self):
        new = self.s.conversations.restart(self.conv, self.card)
        self.assertEqual(self.s.conversations.get_state(new["id"])["card_status"]["Dragon"], "Gold")
        state = {**self.s.conversations.get_state(new["id"]), "grow_log": {"day": 1, "done": []}}
        self.assertIn("grow_log", normalize_state(state))
        self.assertIn("start_sheet", normalize_state(state))


class Takeover(unittest.TestCase):
    STORY = ("Ottilie glanced back at you with a smirk. \"This beauty was forged in dragonfire,\" she said, running a "
             "hand along the black blade and tracing its runes with care before turning away up the long stairs.")

    def test_the_narrator_does_not_play_the_player(self):
        taken = self.STORY + "\n\nAren raised an eyebrow, intrigued.\n\n\"Is that so?\" he said. \"Show me.\"\n\nOttilie laughed."
        self.assertEqual(canon.cut_player_speech(taken, "Aren"), self.STORY)
        spoken = self.STORY + "\n\nAren nodded. \"Fine,\" Aren said."
        self.assertEqual(canon.cut_player_speech(spoken, "Aren"), self.STORY)

    def test_second_person_narration_does_not_speak_for_the_player(self):
        taken = self.STORY + "\n\n\"I'll make it,\" you said firmly.\n\nOttilie laughed."
        self.assertEqual(canon.cut_player_speech(taken, "Aren"), self.STORY + "\n\nOttilie laughed.")
        asked = self.STORY + "\n\n\"What do you say?\" she asked."
        self.assertEqual(canon.cut_player_speech(asked, "Aren"), asked)

    def test_narration_about_the_player_stays(self):
        about = self.STORY + "\n\nAren's uniform trim caught the light.\n\nAren could see the ledge ahead."
        self.assertEqual(canon.cut_player_speech(about, "Aren"), about)
        short = "Aren, wake up.\n\n\"Now,\" she said."
        self.assertEqual(canon.cut_player_speech(short, "Aren"), short)


class Stats(unittest.TestCase):
    def test_only_the_stats_the_player_touched_are_asked_about(self):
        stats = [{"name": "Strength (STR)",
                  "description": "Grows with melee practice: a sparring match, a duel or a drill."},
                 {"name": "Bond", "description": "Grows when {{user}} meets a dragon as one of two equals."}]

        def asked(mine, reply="Fine."):
            return [s["name"] for s in levels.concerned(stats, [(mine, reply)], "Ada")]

        self.assertEqual(asked("I check my STR."), ["Strength (STR)"])
        self.assertEqual(asked("I go sparring."), ["Strength (STR)"])
        self.assertEqual(asked("A dragon is my equal."), ["Bond"])
        self.assertEqual(asked("I drink tea.", "Recruits are sparring and dueling dragons."), [])


class Package(unittest.TestCase):
    def test_the_card_file_takes_its_cover_and_ending_pictures_along(self):
        png = bytes([137]) + b"PNG" + bytes([13, 10, 26, 10]) + b"0" * 32
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "a.png").write_bytes(png)
            data = {"cover": "/api/uploads/a.png", "endings": [{"name": "E", "picture": "/api/uploads/a.png"}]}
            raw = backups.pack_card(data, "C", {"/api/uploads/": Path(tmp)}, Path(tmp))
            _, got = backups.unpack_card(raw, Path(tmp) / "out", "/api/cardpics/1/imported")
        self.assertTrue(got["cover"].startswith("/api/cardpics/1/imported/"))
        self.assertEqual(got["endings"][0]["picture"], got["cover"])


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
