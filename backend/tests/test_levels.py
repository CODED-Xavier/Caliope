"""app/levels.py: what a card's stats and levels do in play."""
import unittest

from app import cardstats, levels
from app.prompts import analysis_schema

from tests.test_core import collect, make_services, new_game


def card(**extra):
    stats = [{"name": "Renown", "kind": "number", "min": 0, "max": 100, "grows": True, "description": "up when seen"},
             {"name": "Talent", "kind": "number", "min": 1, "max": 10},
             {"name": "Body", "kind": "ladder", "rungs": ["D-", "D", "D+"], "grows": True}]
    return {"card_stats": {"stats": stats}, **extra}


def sheet(**values):
    return {"card_status": {"Renown": "10", "Talent": "5", "Body": "D- [95/100]", **values}}


class Growing(unittest.TestCase):
    def test_only_marked_stats_with_a_value_that_can_move(self):
        self.assertEqual([s["name"] for s in levels.growing(card(), sheet())], ["Renown", "Body"])
        self.assertEqual([s["name"] for s in levels.growing(card(), sheet(Body="D-"))], ["Renown"])  # no bar, no EXP

    def test_locked_and_fight_stats_are_left_alone(self):
        state = {**sheet(), "sheet_locks": {"Renown": "0"}}
        self.assertEqual(levels.growing(card(), state, {"stats": ["Body"]}), [])

    def test_a_card_without_the_mark_changes_nothing(self):
        plain = {"card_stats": {"stats": [{"name": "Renown", "kind": "number"}]}}
        self.assertEqual(levels.growing(plain, sheet()), [])
        self.assertFalse(cardstats.normalize(plain["card_stats"])["stats"][0]["grows"])

    def test_the_app_adds_the_cards_step(self):
        state = sheet()
        lines = levels.apply(card(), state, [{"stat": "renown", "direction": "up", "size": "medium"},
                                             {"stat": "Body", "direction": "up", "size": "big"}])
        self.assertEqual(state["card_status"]["Renown"], "15")
        self.assertEqual(state["card_status"]["Body"], "D [5/100]")  # EXP fills the bar and raises the grade
        self.assertEqual(len(lines), 2)

    def test_a_drop_needs_a_sign_of_harm(self):
        down = [{"stat": "Renown", "direction": "down", "size": "medium"}]
        calm = [("I look around.", "The guard nods and climbs the stairs.")]
        hurt = [("I jump.", "You land badly and a wound opens on your leg.")]
        state = sheet()
        self.assertEqual(levels.apply(card(), state, down, exchanges=calm), [])
        self.assertEqual(state["card_status"]["Renown"], "10")
        self.assertTrue(levels.apply(card(), state, down, exchanges=hurt))
        self.assertNotEqual(state["card_status"]["Renown"], "10")

    def test_limits_and_once_a_day(self):
        state = sheet(Renown="1", Body="D [1/100]")
        down = [{"stat": "Renown", "direction": "down", "size": "big"}, {"stat": "Body", "direction": "down", "size": "big"}]
        levels.apply(card(), state, down, day=3)
        self.assertEqual((state["card_status"]["Renown"], state["card_status"]["Body"]), ("0", "D [0/100]"))
        up = [{"stat": "Renown", "direction": "up", "size": "small"}]
        self.assertTrue(levels.apply(card(), state, up, day=3))
        self.assertEqual(levels.apply(card(), state, up, day=3), [])
        self.assertTrue(levels.apply(card(), state, up, day=4))

    def test_unknown_things_are_ignored(self):
        state = sheet()
        self.assertEqual(levels.apply(card(), state, [{"stat": "Talent", "direction": "up", "size": "big"},
                                                      {"stat": "Renown", "direction": "up", "size": "huge"}, "x"]), [])

    def test_asked_only_when_the_exchange_names_it_about_you(self):
        stats = levels.growing(card(), sheet())
        self.assertFalse(levels.mentioned(stats, [("I wave", "The renown of the duke is great.")]))
        self.assertTrue(levels.mentioned(stats, [("I wave", "Your renown grows.")]))

    def test_the_second_call_picks_from_lists(self):
        stats = levels.growing(card(), sheet())
        shape = analysis_schema("lite", only={"stat_changes"}, grow_stats=stats)
        self.assertEqual(list(shape["properties"]), ["stat_changes"])
        self.assertEqual(shape["properties"]["stat_changes"]["items"]["properties"]["stat"]["enum"], ["Renown", "Body"])


def ranked():
    stats = [{"name": "Magic tier", "group": "tier", "kind": "ladder", "rungs": ["1-Circle", "2-Circle", "3-Circle"],
              "levels": [{"name": "1-Circle", "unlocks": "sparks and light"}, {"name": "2-Circle", "unlocks": "fire bolts"}]},
             {"name": "Body", "kind": "ladder", "rungs": ["D-", "D", "D+"],
              "levels": [{"name": "Weak", "from": "D-", "to": "D", "unlocks": "a long run"},
                         {"name": "Fit", "from": "D+", "unlocks": "a wall climb"}]}]
    return {"card_stats": {"stats": stats}}


class Unlocks(unittest.TestCase):
    state = {"card_status": {"Magic tier": "2-Circle", "Body": "D [10/100]"}}

    def test_told_only_when_the_message_is_about_the_stat(self):
        self.assertEqual(levels.unlocks_block(ranked(), self.state, "I wave"), "")
        self.assertIn("Magic tier 2-Circle: fire bolts", levels.unlocks_block(ranked(), self.state, "I cast at the door"))
        block = levels.unlocks_block(ranked(), self.state, "I test my body")
        self.assertIn("Body D: a long run", block)
        self.assertNotIn("fire bolts", block)

    def test_a_new_level_is_shown_once(self):
        after = {"card_status": {"Magic tier": "2-Circle", "Body": "D+ [0/100]"}}
        self.assertEqual(levels.unlocked(ranked(), self.state, after), ["Unlocked (Body D+): a wall climb"])
        self.assertEqual(levels.unlocked(ranked(), after, after), [])
        self.assertEqual(levels.unlocked(ranked(), {"card_status": {}}, after), [])  # a sheet just filled unlocks nothing


class OutOfReach(unittest.TestCase):
    card = {"card_stats": {**ranked()["card_stats"], "combat": {"style": "challenging"}}}
    state = {"card_status": {"Magic tier": "1-Circle"}}

    def hit(self, text, card=None, state=None):
        return levels.out_of_reach(card or self.card, state or self.state, text)

    def test_casting_above_your_circle_fails(self):
        for text in ("I cast a 3-Circle spell.", "I try to cast a 3rd circle storm at the wall.",
                     "*casts a Circle 3 flame*", "Eu conjuro uma magia de 3º círculo."):
            self.assertEqual(self.hit(text), {"stat": "Magic tier", "wanted": "3-Circle", "have": "1-Circle"}, text)

    def test_what_is_not_an_attempt(self):
        for text in ("I cast a 1-Circle light.", "I watch her cast a 3rd circle spell.", "Can I cast a 3rd circle spell?",
                     "I do not cast a 3-Circle spell.", 'I say "I cast a 3-Circle spell"', "/ask do I use 3-Circle spells",
                     "I cast it. [Override: 3-Circle works]", "I read about the 3-Circle."):
            self.assertIsNone(self.hit(text), text)

    def test_free_style_fights_and_unknown_sheets_change_nothing(self):
        text = "I cast a 3-Circle spell."
        self.assertIsNone(self.hit(text, card=ranked()))
        self.assertIsNone(self.hit(text, state={**self.state, "fight": {"active": True}}))
        self.assertIsNone(self.hit(text, state={"card_status": {}}))
        self.assertEqual(self.hit(text, state={"card_status": {"Magic tier": "None"}})["have"], "none")

    def test_the_ai_is_told_it_fails(self):
        self.assertIn("does NOT", levels.reach_block(self.card, self.state, "I cast a 2-Circle bolt"))
        self.assertEqual(levels.reach_block(self.card, self.state, "I wave"), "")


class InPlay(unittest.IsolatedAsyncioTestCase):
    async def test_a_step_the_model_names_is_added_by_the_app(self):
        s = make_services()
        cid = new_game(s, card_stats=card()["card_stats"])
        state = s.conversations.get_state(cid)
        state["card_status"] = sheet()["card_status"]
        s.conversations.save_state(cid, state)
        s.llm.analysis = {"stat_changes": [{"stat": "Renown", "direction": "up", "size": "big"}]}
        await collect(s.engine.send(cid, "I bow to the crowd and my renown grows"))
        self.assertEqual(s.conversations.get_state(cid)["card_status"]["Renown"], "20")
        self.assertIn("stat_changes", s.llm.chat_calls[-1][1]["properties"])


if __name__ == "__main__":
    unittest.main()
