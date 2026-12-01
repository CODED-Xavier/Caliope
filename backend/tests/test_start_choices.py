"""The start screen: choices that depend on the chosen start, values that begin as "none", and app counters hidden."""
import unittest

from app import cardstats, prompts, statusbook, systems
from tests.test_core import make_services, new_game

TEMPLATE = """INFO
"
Tier: [Tier] | Affiliation: [Dept/House/Club] | Rank: [Title, or none]
Combat Log: Battles Today: [N] ([Mult]) | Total: [Total] | Breakthrough: [Req]
Condition: [State]"""

STATS = {"stats": [{"name": "Sword", "kind": "ladder", "group": "tier", "rungs": ["Beginner", "Expert"]},
                   {"name": "Magic tier", "kind": "ladder", "group": "tier", "rungs": ["1-Circle", "2-Circle"]}]}

SYSTEMS = {"stats": [
    {"key": "Specialty", "kind": "choice", "options": ["Undecided", "Knight"], "start": "Undecided",
     "extra_options": {"Night route": ["Smuggler"]}},
    {"key": "Year", "kind": "number", "min": 1, "max": 3, "start": 1, "hidden_at_start": True}]}


class SystemsStartTests(unittest.TestCase):
    def test_a_start_adds_its_own_choices(self):
        sys_def = systems.normalize(SYSTEMS)
        dark = systems.for_start(sys_def, "Night route")
        self.assertEqual(dark["stats"][0]["options"], ["Undecided", "Knight", "Smuggler"])
        self.assertEqual(systems.for_start(sys_def, "Default")["stats"][0]["options"], ["Undecided", "Knight"])
        self.assertEqual(sys_def["stats"][0]["options"], ["Undecided", "Knight"])  # the card itself is not changed
        st = systems.merge_state(dark, {"values": {"Specialty": "Smuggler"}})
        self.assertEqual(st["values"]["Specialty"], "Smuggler")

    def test_hidden_at_start_is_kept(self):
        got = systems.normalize(SYSTEMS)["stats"]
        self.assertTrue(got[1]["hidden_at_start"])
        self.assertNotIn("hidden_at_start", got[0])


class NoneTests(unittest.TestCase):
    def fill(self, values):
        return cardstats.fill_none(cardstats.normalize(STATS), TEMPLATE, "", values)

    def test_tiers_left_blank_are_written_as_none(self):
        self.assertEqual(self.fill({"Tier": "Sword: Expert"})["Tier"], "Sword: Expert; Magic tier: none")
        self.assertEqual(self.fill({})["Tier"], "Sword: none; Magic tier: none")
        self.assertEqual(self.fill({"Tier": "None"})["Tier"], "Sword: none; Magic tier: none")

    def test_text_the_app_does_not_understand_is_left_alone(self):
        self.assertEqual(self.fill({"Tier": "Unregistered"})["Tier"], "Unregistered")

    def test_a_field_whose_hint_allows_none_starts_as_none(self):
        got = self.fill({})
        self.assertEqual(got["Rank"], "none")
        self.assertNotIn("Affiliation", got)
        self.assertNotIn("Condition", got)
        self.assertEqual(self.fill({"Rank": "The Quiet Blade"})["Rank"], "The Quiet Blade")

    def test_tracker_is_told_not_to_invent_what_is_none(self):
        line = statusbook.tracker_lines({"card_status": {"Rank": "none"}}, TEMPLATE)
        self.assertIn("never invent", line)
        self.assertNotIn("never invent", statusbook.tracker_lines({"card_status": {"Rank": "Hero"}}, TEMPLATE))


class CountersTests(unittest.TestCase):
    def test_the_group_with_the_apps_fight_counters_is_not_asked_at_start(self):
        card = {"information": {"post_history": TEMPLATE}}
        shown = statusbook.start_sheet(card, "", counters=("Battles Today", "Total"))["groups"]
        keys = [f["key"] for g in shown for f in g["fields"]]
        self.assertNotIn("Breakthrough", keys)
        self.assertNotIn("Total", keys)
        self.assertIn("Condition", keys)
        every = [f["key"] for g in statusbook.start_sheet(card)["groups"] for f in g["fields"]]
        self.assertIn("Breakthrough", every)


class CompleteSheetTests(unittest.TestCase):
    def test_a_hint_can_give_the_starting_value(self):
        card = {"information": {"post_history": "INFO\nCondition: [State=Healthy] | Affiliation: [House]"}}
        fields = {f["key"]: f for g in statusbook.start_sheet(card)["groups"] for f in g["fields"]}
        self.assertEqual((fields["Condition"]["value"], fields["Condition"]["hint"]), ("Healthy", "State"))
        self.assertEqual(fields["Affiliation"]["value"], "")

    def test_a_choice_can_demand_a_pick(self):
        raw = {"stats": [{"key": "Path", "kind": "choice", "options": ["Undecided", "Knight"], "must_choose": True}]}
        self.assertTrue(systems.normalize(raw)["stats"][0]["must_choose"])

    def test_the_whole_appearance_reaches_the_aedo(self):
        look = "a" * 500 + " black haori"
        state = {"player": {"name": "Kai", "description": look}}
        self.assertIn("black haori", prompts.describe_player(state, numbers=False))


class CreateTests(unittest.TestCase):
    def test_a_new_game_keeps_the_dark_choice_and_the_nones(self):
        s = make_services()
        base = s.conversations.get(new_game(s, information={"post_history": "Rules.\n\n" + TEMPLATE}, card_stats=STATS,
                                            systems=SYSTEMS,
                                            starts=[{"id": "dark", "name": "Night route", "opening": "Dark."}]))
        card = s.scenarios.get(base["scenario_id"])
        cid = s.conversations.create(card, setup="app", start="dark", card_status={"Tier": "Sword: Expert"},
                                     systems_state={"values": {"Specialty": "Smuggler"}})["id"]
        st = s.conversations.get_state(cid)
        self.assertEqual(st["systems"]["values"]["Specialty"], "Smuggler")
        self.assertEqual(st["card_status"]["Tier"], "Sword: Expert; Magic tier: none")
        self.assertEqual(st["card_status"]["Rank"], "none")
        self.assertIn("Smuggler", s.conversations.get(cid)["scenario"]["systems"]["stats"][0]["options"])
        s.conversations.refresh_from_card(cid, card)  # ⟳ Update from card keeps this start's choices
        self.assertIn("Smuggler", s.conversations.get(cid)["scenario"]["systems"]["stats"][0]["options"])
        self.assertEqual(s.conversations.get_state(cid)["systems"]["values"]["Specialty"], "Smuggler")


if __name__ == "__main__":
    unittest.main()
