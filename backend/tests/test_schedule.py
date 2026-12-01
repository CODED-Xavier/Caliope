"""M7 stage 2: the card's schedules and goals bring people in, only when you arrive, time skips or the part of the
day changes."""
import unittest

from app import scene
from app.scenarios import normalize_scenario
from app.worldtime import normalize_calendar

from tests.test_core import collect, make_services

CAL = normalize_calendar({"enabled": True, "weekdays": ["One", "Two"], "months": [{"name": "First", "days": 30}],
                          "start": {"hour": 9}})
PLACES = [{"name": "Hall", "aliases": []}, {"name": "Library", "aliases": ["the stacks"]}]


def row(place, days=(), parts=(), from_day=0):
    return {"place": place, "days": list(days), "parts": list(parts), "from_day": from_day}


def due(schedule, location="Library", cal=CAL, minutes=0, places=PLACES):
    card = [{"name": "Vesna", "schedule": schedule}]
    return scene.scheduled(card, [{"name": "Vesna"}], places, location, cal, {"clock": {"minutes": minutes}}) == ["Vesna"]


class CardFields(unittest.TestCase):
    def test_schedule_and_goal_are_kept_and_cleaned(self):
        npc = normalize_scenario({"npcs": [{"name": "Vesna", "goal": "  find the key  ", "schedule": [
            {"place": "Library", "days": ["One"], "parts": ["morning", "teatime"], "from_day": "3"},
            {"place": ""}, "junk"]}]})["npcs"][0]
        self.assertEqual(npc["goal"], "find the key")
        self.assertEqual(npc["schedule"], [row("Library", ["One"], ["morning"], 3)])

    def test_a_character_without_them_is_unchanged(self):
        npc = normalize_scenario({"npcs": [{"name": "Wren"}]})["npcs"][0]
        self.assertNotIn("goal", npc)
        self.assertNotIn("schedule", npc)


class WhoIsScheduled(unittest.TestCase):
    def test_place_day_and_part(self):
        self.assertTrue(due([row("Library", ["One"], ["morning"])]))
        self.assertTrue(due([row("Library")], location="the stacks"))
        self.assertFalse(due([row("Library", ["Two"])]))
        self.assertFalse(due([row("Library", parts=["night"])]))
        self.assertFalse(due([row("Library")], location="Hall"))
        self.assertTrue(due([row("Library", ["Two"], ["morning"])], minutes=24 * 60))

    def test_the_first_row_that_matches_wins(self):
        rows = [row("Hall", parts=["morning"]), row("Library")]
        self.assertFalse(due(rows))
        self.assertTrue(due(rows, location="Hall"))

    def test_from_a_day_on(self):
        self.assertFalse(due([row("Library", from_day=2)]))
        self.assertTrue(due([row("Library", from_day=2)], minutes=24 * 60))

    def test_without_a_calendar_only_plain_rows_count(self):
        self.assertTrue(due([row("Library")], cal={}))
        self.assertFalse(due([row("Library", parts=["morning"])], cal={}))
        self.assertFalse(due([row("Library", ["One"])], cal={}))

    def test_a_card_without_places_has_no_schedule(self):
        self.assertFalse(due([row("Library")], places=[]))

    def test_those_you_know_come_first(self):
        card = [{"name": n, "schedule": [row("Library")]} for n in ("A", "B", "C")]
        npcs = [{"name": "A", "met": False}, {"name": "B", "met": True}, {"name": "C", "met": True, "relationship": 40},
                ]
        self.assertEqual(scene.scheduled(card, npcs, PLACES, "Library", {}, {}), ["C", "B", "A"])


class ByTheSchedule(unittest.TestCase):
    MORNING, NOON = ["Library", "1", "morning"], ["Library", "1", "midday"]

    def test_one_new_person_a_turn_and_only_at_a_change(self):
        sc = scene.apply_schedule({}, ["A", "B"], self.MORNING)
        self.assertEqual((sc["here"], sc["agenda"]), (["A"], ["A"]))
        self.assertEqual(scene.apply_schedule(sc, ["A", "B"], self.MORNING)["here"], ["A"])

    def test_a_new_part_of_the_day_takes_out_who_you_never_spoke_to(self):
        sc = scene.apply_schedule({"here": ["Wren"]}, ["A"], self.MORNING)
        self.assertEqual(sc["here"], ["Wren", "A"])
        self.assertEqual(scene.apply_schedule(sc, [], self.NOON)["here"], ["Wren"])
        spoken = scene.apply_player(sc, '"A, hello."', ["A", "Wren"], PLACES)
        self.assertIn("A", scene.apply_schedule(spoken, [], self.NOON)["here"])

    def test_who_is_still_due_stays(self):
        sc = scene.apply_schedule({}, ["A"], self.MORNING)
        self.assertEqual(scene.apply_schedule(sc, ["A"], self.NOON)["here"], ["A"])

    def test_removed_by_you_is_not_brought_back(self):
        sc = scene.apply_schedule({"out": ["A"]}, ["A", "B"], self.MORNING)
        self.assertEqual(sc["here"], ["B"])


class Block(unittest.TestCase):
    def test_goal_and_strangers(self):
        text = scene.block([{"name": "Vesna", "relationship": 0, "stranger": True, "goal": "find the key"}], [], [])
        self.assertIn("Wants: find the key.", text)
        self.assertIn("You do not know each other yet.", text)


class InTheGame(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.s = make_services()
        self.llm = self.s.engine.llm
        self.llm.reply = "The room is quiet."

    def game(self, **extra):
        data = {"name": "Schedule test", "mode": "gm_world", "features": {"tracker": "off"},
                "places": [{"name": "Hall"}, {"name": "Library"}],
                "npcs": [{"name": "Vesna", "met": False, "goal": "find the key", "schedule": [row("Library")]},
                         {"name": "Wren"}], **extra}
        return self.s.conversations.create(self.s.scenarios.create(data))["id"]

    def here(self, cid):
        return self.s.conversations.get_state(cid).get("present", {}).get("here")

    def prompt(self):
        return "\n".join(m["content"] for m in self.llm.stream_calls[-1])

    async def say(self, cid, text):
        events = await collect(self.s.engine.send(cid, text))
        self.assertFalse([e for e in events if e["type"] == "error"], events)

    async def test_arriving_brings_the_scheduled_person_into_the_prompt(self):
        cid = self.game()
        await self.say(cid, "I look around.")
        self.assertEqual(self.here(cid), [])
        await self.say(cid, "I walk to the Library.")
        self.assertEqual(self.here(cid), ["Vesna"])
        self.assertIn("Wants: find the key.", self.prompt())
        self.assertIn("You do not know each other yet.", self.prompt())
        self.s.engine.undo(cid)
        self.assertEqual(self.here(cid), [])

    async def test_a_short_wait_still_counts_as_time_skipping(self):
        cid = self.game(calendar={"enabled": True, "weekdays": ["One", "Two"], "months": [{"name": "First", "days": 30}]})
        await self.say(cid, "I walk to the Library.")
        await self.say(cid, "/wait 5 minutes")
        self.assertEqual(self.here(cid), ["Vesna"])

    async def test_someone_the_story_brought_is_not_called_a_stranger(self):
        cid = self.game()
        await self.say(cid, '"Vesna, hello."')
        self.assertNotIn("You do not know each other yet.", self.prompt())

    async def test_off_while_a_planned_scene_runs(self):
        cid = self.game(default_start={"scenes": ["The bell rings.\n\nThe doors close.\n\nA long silence."]})
        await self.say(cid, "I walk to the Library.")
        self.assertIn("## Planned scene", self.prompt())
        self.assertEqual(self.here(cid), [])

    async def test_updating_the_game_from_the_card_brings_schedules_to_old_games(self):
        cid = self.game(npcs=[{"name": "Vesna"}, {"name": "Wren"}])
        sid = self.s.conversations.get(cid)["scenario_id"]
        card = self.s.scenarios.get(sid)
        card["data"]["npcs"][0]["schedule"] = [row("Library")]
        self.s.scenarios.update(sid, card["data"])
        self.s.conversations.refresh_from_card(cid, self.s.scenarios.get(sid))
        await self.say(cid, "I walk to the Library.")
        self.assertEqual(self.here(cid), ["Vesna"])


if __name__ == "__main__":
    unittest.main()
