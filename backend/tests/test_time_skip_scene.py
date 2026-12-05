"""After time passes the model is told to open a new scene; copies are looked for further back."""
import asyncio
import unittest

from app import pacing
from tests.test_core import make_services

CAL = {"enabled": True, "preset": "earth", "weekdays": ["Monday", "Tuesday"], "months": [{"name": "March", "days": 31}],
       "hours_per_day": 24, "start": {"year": 1, "month": 1, "day": 1, "hour": 8, "minute": 0, "weekday": 0}}


class TimeSkipSceneTests(unittest.TestCase):
    def sent(self, text):
        s = make_services()
        card = s.scenarios.create({"name": "Clock card", "mode": "gm_world", "calendar": CAL, "opening_message": "Morning."})
        conv = s.conversations.create(card, player_name="Ilse")

        async def run():
            async for _ in s.engine.send(conv["id"], text):
                pass
        asyncio.run(run())
        return "\n".join(m["content"] for m in s.llm.stream_calls[0])

    def test_a_wait_asks_for_a_new_scene(self):
        self.assertIn(pacing.NEW_SCENE, self.sent("/wait until evening"))

    def test_an_ordinary_message_does_not(self):
        self.assertNotIn(pacing.NEW_SCENE, self.sent("I look around."))


class FartherCopyTests(unittest.TestCase):
    def test_a_paragraph_copied_from_several_replies_ago_is_cut(self):
        old = "The commander looked up from the parchment he had been studying, his gaze narrowing as it settled on your trim."
        other = [f"Reply number {n}: something else entirely happens in the yard, with its own long description of it." for n in range(6)]
        new = "You reach the board and read the four missions pinned there, each sealed with a different colour of wax."
        reply, _ = pacing.cut_copied(old + "\n\n" + new + "\n\n" + new[::-1] * 4, [old, *other])
        self.assertNotIn("parchment", reply)



class StatLineTests(unittest.TestCase):
    def test_made_up_sheet_lines_are_cut(self):
        text = ("The bond takes hold.\n\n**Bond Resonance: 45**\n\n**『Phalanx Spark - Discharge』**\n\n**Strength (STR):**\n\n"
                "**Command Board:**\n\nShe lands. **Strength: 3** stays inside a sentence.\n\n**")
        got = pacing.drop_sheet_lines(text, ["Strength (STR)"])
        for gone in ("Resonance: 45", "Discharge", "**Strength (STR):**"):
            self.assertNotIn(gone, got)
        for kept in ("The bond takes hold.", "**Command Board:**", "stays inside a sentence."):
            self.assertIn(kept, got)
        self.assertFalse(got.endswith("**"))

    def test_a_scene_break_copied_to_the_edges_of_a_reply_is_cut(self):
        for text in ("* * *\n\nYou wake.", "You wake.\n\n* *", "* * *\nYou wake.\n\n* * *"):
            self.assertEqual(pacing.drop_sheet_lines(text, []), "You wake.")
        self.assertEqual(pacing.drop_sheet_lines("Dusk.\n\n* * *\n\nDawn.", []), "Dusk.\n\n* * *\n\nDawn.")

    def test_a_reply_of_only_such_lines_is_left_as_it_is(self):
        self.assertEqual(pacing.drop_sheet_lines("**Mood: 3**", []), "**Mood: 3**")


class SceneBreakTests(unittest.TestCase):
    def test_after_a_wait_the_last_reply_ends_with_a_scene_break(self):
        s = make_services()
        card = s.scenarios.create({"name": "Clock card", "mode": "gm_world", "calendar": CAL, "opening_message": "Morning."})
        conv = s.conversations.create(card, player_name="Ilse")

        async def run():
            for text in ("I look around.", "/wait until evening"):
                async for _ in s.engine.send(conv["id"], text):
                    pass
        asyncio.run(run())
        wait_call = next(c for c in s.llm.stream_calls if pacing.NEW_SCENE in c[-1]["content"])
        before = [m for m in wait_call if m["role"] == "assistant"][-1]["content"]
        self.assertTrue(before.endswith(pacing.SCENE_BREAK))
        self.assertFalse(any(pacing.SCENE_BREAK in m["content"] for m in s.conversations.list_messages(conv["id"])))


class FromDayTests(unittest.TestCase):
    def test_a_character_cannot_enter_the_scene_before_their_day(self):
        s = make_services()
        card = s.scenarios.create({"name": "Late arrival", "mode": "gm_cast", "calendar": CAL, "opening_message": "Morning.",
                                   "npcs": [{"name": "Odile", "description": "A late arrival.", "from_day": 3,
                                             "in_prompt": False, "met": False},
                                            {"name": "Brann", "description": "A guard.", "in_prompt": False}]})
        self.assertEqual(card["data"]["npcs"][0]["from_day"], 3)
        conv = s.conversations.create(card, player_name="Ilse")

        def ask(text):
            async def run():
                async for _ in s.engine.send(conv["id"], text):
                    pass
            asyncio.run(run())
            return s.llm.stream_calls[-1][-1]["content"]

        got = ask('"Odile, hello." "Brann, hello."')
        self.assertIn("- Brann", got)
        self.assertNotIn("- Odile", got)
        ask("/wait 2 days")
        self.assertIn("- Odile", ask('"Odile, are you there?"'))


class FromDayStartTests(unittest.TestCase):
    def test_a_start_that_begins_with_them_ignores_the_day(self):
        s = make_services()
        card = s.scenarios.create({"name": "Later", "mode": "gm_cast", "calendar": CAL, "opening_message": "Morning.",
                                   "starts": [{"id": "after", "name": "After", "opening": "Later.", "focus": ["Odile"]}],
                                   "npcs": [{"name": "Odile", "description": "A late arrival.", "from_day": 3, "in_prompt": False},
                                            {"name": "Brann", "description": "A guard.", "in_prompt": False}]})
        conv = s.conversations.create(card, player_name="Ilse", start="after")

        async def run():
            async for _ in s.engine.send(conv["id"], '"Odile, hello."'):
                pass
        asyncio.run(run())
        self.assertIn("- Odile", s.llm.stream_calls[-1][-1]["content"])


class OnlyIfTests(unittest.TestCase):
    def test_a_character_enters_the_scene_only_once_the_sheet_says_so(self):
        s = make_services()
        card = s.scenarios.create({"name": "Pact", "mode": "gm_cast", "opening_message": "Morning.",
                                   "sheet_template": "Pact: [None or the colour]",
                                   "default_start": {"values": {"Pact": "None"}},
                                   "npcs": [{"name": "Odile", "description": "A spirit.", "only_if": "not Pact: None", "in_prompt": False},
                                            {"name": "Brann", "description": "A guard.", "in_prompt": False}]})
        self.assertEqual(card["data"]["npcs"][0]["only_if"], "not Pact: None")
        conv = s.conversations.create(card, player_name="Ilse")

        def ask():
            async def run():
                async for _ in s.engine.send(conv["id"], '"Odile, hello." "Brann, hello."'):
                    pass
            asyncio.run(run())
            return s.llm.stream_calls[-1][-1]["content"]

        got = ask()
        self.assertIn("- Brann", got)
        self.assertNotIn("- Odile", got)
        state = s.conversations.get_state(conv["id"])
        state["card_status"] = {**(state.get("card_status") or {}), "Pact": "Blue"}
        s.conversations.save_state(conv["id"], state)
        self.assertIn("- Odile", ask())


class OnlyIfBondTurnTests(unittest.TestCase):
    def test_the_message_that_changes_the_sheet_already_has_them_in_the_scene(self):
        s = make_services()
        card = s.scenarios.create({"name": "Pact", "mode": "gm_cast", "opening_message": "Morning.", "calendar": CAL,
                                   "sheet_template": "Pact: [None or the colour]",
                                   "default_start": {"values": {"Pact": "None"}},
                                   "field_rules": [{"field": "Pact", "start": "None",
                                                    "turns": {"to": "Blue|Red", "day": 1, "words": ["pact is made"],
                                                              "player": ["i touch"]}}],
                                   "npcs": [{"name": "Odile", "description": "A spirit.", "only_if": "not Pact: None",
                                             "in_prompt": False},
                                            {"name": "Brann", "description": "A guard.", "in_prompt": False}]})
        conv = s.conversations.create(card, player_name="Ilse")

        async def run():
            async for _ in s.engine.send(conv["id"], '"Odile, hello." "Brann, hello." I touch the stone.'):
                pass
        asyncio.run(run())
        scene = s.llm.stream_calls[0][-1]["content"].split("## In the scene")[1].split("## ")[0]
        self.assertIn("- Odile", scene)


class ColourWordTests(unittest.TestCase):
    def test_a_word_the_card_lists_for_a_value_counts_as_it(self):
        from app.cardextras import _value, normalize_field_rules
        turns = normalize_field_rules([{"field": "Colour", "start": "None", "turns": {
            "to": "Red|Black|White", "day": 3, "near": ["scale"], "also": {"Black": ["obsidian", "ebony"]}}}])[0]["turns"]
        for seed in range(3):
            self.assertEqual(_value(turns, ["her obsidian scales shone"], seed), "Black")


if __name__ == "__main__":
    unittest.main()
