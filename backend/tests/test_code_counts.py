"""Audit 3.14, stage B: study EXP, numbers, time and weather, a sheet in lines and chapter titles are read by code."""
import unittest

from app import codetrack, sheetchat

from tests.test_core import collect, make_services


class Reading(unittest.TestCase):
    def test_study_needs_the_stat_and_a_deed(self):
        read = lambda t: codetrack.study_events(t, ["Body", "INT"])
        self.assertEqual(read("I train my Body at dawn."), [{"event": "training", "stat": "Body"}])
        self.assertEqual(read("Eu estudo para subir INT."), [{"event": "study", "stat": "INT"}])
        for not_done in ("I train.", "I will train my Body tomorrow.", "Should I study INT?", "\"I train my Body,\" she says."):
            self.assertEqual(read(not_done), [], not_done)

    def test_only_numbers_the_story_states(self):
        self.assertEqual(codetrack.counted("The blade lands: you take 5 slashing damage. You spend 3 Mana.", ["Mana"]),
                         (-5, [{"resource": "Mana", "delta": -3, "reason": ""}]))
        self.assertEqual(codetrack.counted("Você recupera 4 de vida. Você gasta 2 de Mana.", ["Mana"]),
                         (4, [{"resource": "Mana", "delta": -2, "reason": ""}]))
        for talk in ("If you cast it, you spend 3 Mana.", "\"You take 5 damage,\" he warns.", "You are hurt."):
            self.assertEqual(codetrack.counted(talk, ["Mana"]), (0, []), talk)

    def test_time_and_weather(self):
        self.assertEqual(codetrack.sky("Night falls. It starts to rain.", "en"), ("night", "rain"))
        self.assertEqual(codetrack.sky("Na manhã seguinte, a chuva para.", "pt-BR"), ("manhã", "céu limpo"))
        self.assertEqual(codetrack.sky("O sol se põe e o céu se abre.", "pt-BR"), ("fim de tarde", "céu limpo"))
        self.assertEqual(codetrack.counted("Se você conjurar, você gasta 3 de Mana.", ["Mana"]), (0, []))
        self.assertEqual(codetrack.sky("\"The storm passes,\" she hopes. He will leave at nightfall.", "en"), ("", ""))

    def test_a_sheet_in_lines(self):
        got = sheetchat.parse_sheet("Name: Ilse\nRace: Elf\nMagic: 8\nTier: Beginner\nGold: 150 gold", ["Tier"])
        self.assertEqual((got["name"], got["race"], got["gold"]), ("Ilse", "Elf", 150))
        self.assertEqual(got["attributes"], [{"name": "Magic", "value": 8}])
        self.assertEqual(got["status"], [{"field": "Tier", "value": "Beginner"}])
        self.assertIsNone(sheetchat.parse_sheet("My name: Ilse. I am an elf who loves books."))
        self.assertIsNone(sheetchat.parse_sheet("Name: Ilse\nRace: Elf\nOrigin: Minor Noble"))  # unknown label: the model
        self.assertIsNone(sheetchat.parse_sheet("Name: Ilse\nRace: Elf\nClass: Mage", ["Tier"]))  # a card field is missing
        listed = sheetchat.parse_sheet("Name: Ilse\nClass: Mage\nAttributes: Magic 4, Martial 8")
        self.assertEqual([a["value"] for a in listed["attributes"]], [4, 8])


class InTheGame(unittest.IsolatedAsyncioTestCase):
    def game(self, s):
        data = {"name": "T", "mode": "gm_world", "features": {"tracker": "full"}, "npcs": [{"name": "Vesna"}]}
        cid = s.conversations.create(s.scenarios.create(data))["id"]
        st = s.conversations.get_state(cid)
        st["resources"] = {"Mana": {"current": 10, "max": 10, "regen": {}}}
        s.conversations.save_state(cid, st)
        return cid

    async def test_numbers_are_applied_without_a_second_call_and_undone(self):
        s = make_services()
        s.settings.update({"auto_summary": False, "tracker_skip": True, "tracker_by_code": True})
        cid = self.game(s)
        s.engine.llm.reply = "A wound opens: you take 5 damage. You spend 3 Mana. Night falls."
        hp = s.conversations.get_state(cid)["player"]["hp"]["current"]
        await collect(s.engine.send(cid, "I wait."))
        st = s.conversations.get_state(cid)
        self.assertEqual((st["player"]["hp"]["current"], st["resources"]["Mana"]["current"], st["time"]), (hp - 5, 7, "night"))
        self.assertEqual(len(s.engine.llm.chat_calls), 0)
        self.assertIn("Time: night", s.conversations.last_message(cid)["meta"]["changes"])
        s.engine.undo(cid)
        st = s.conversations.get_state(cid)
        self.assertEqual((st["player"]["hp"]["current"], st["resources"]["Mana"]["current"]), (hp, 10))

    async def test_a_chapter_names_itself(self):
        s = make_services()
        s.settings.update({"auto_summary": False})
        cid = self.game(s)
        st = s.conversations.get_state(cid)
        st["location"] = "Library"
        s.conversations.save_state(cid, st)
        s.engine.llm.reply = "Vesna waits by the shelves."
        await collect(s.engine.send(cid, "I greet Vesna."))
        await collect(s.engine.send(cid, "I sit."))
        before = len(s.engine.llm.chat_calls)
        out = await s.cantos.close(cid)
        self.assertEqual(out["closed"]["title"], "Library · Vesna")
        self.assertEqual(len(s.engine.llm.chat_calls), before)


if __name__ == "__main__":
    unittest.main()
