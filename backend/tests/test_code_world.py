"""Done by code instead of the tracker: time, appointments, place and mood."""
import unittest

from app import guard, jukebox, loot, places, signals, worldtime

CAL = worldtime.normalize_calendar({"enabled": True, "preset": "earth"})  # starts on a Monday at 08:00


class TimeTests(unittest.TestCase):
    def test_minutes_by_what_you_do(self):
        self.assertEqual(signals.exchange_minutes('"Hi."', "She nods."), 2)
        self.assertEqual(signals.exchange_minutes("I eat lunch with her.", "The soup is warm."), 45)
        self.assertEqual(signals.exchange_minutes("Eu viajo até a vila.", "A estrada é longa."), 30)
        self.assertEqual(signals.exchange_minutes('"Shall we have lunch?"', "Maybe."), 2)  # only said, not done

    def test_plans_that_name_a_day(self):
        found = worldtime.appointments_in(CAL, '"Meet me on Friday at noon."', "She nods.", 0)
        self.assertEqual(found, [{"text": "Meet me on Friday at noon.", "when": "Meet me on Friday at noon."}])
        self.assertTrue(worldtime.appointments_in(CAL, "I wave.", '"The festival is tomorrow," she says.', 0))
        self.assertTrue(worldtime.appointments_in(CAL, '"Te vejo amanhã."', "", 0))

    def test_no_plan_no_appointment(self):
        for text in ("It rained on Friday.", "We met yesterday for class.", "I won't meet you tomorrow.",
                     "Meet me sometime.", "'Maybe I should meet her tomorrow.'"):
            self.assertEqual(worldtime.appointments_in(CAL, text, "", 0), [], text)


class PlaceAndMoodTests(unittest.TestCase):
    PLACES = places.normalize_places([{"name": "Grand Hall"}, {"name": "Library", "aliases": ["archive"]}])

    def test_a_narrated_arrival(self):
        from app.places import NARRATED
        text = 'The guard led them to the edge of the Library. "Grand Hall is behind us," he said.'
        self.assertEqual(places.destination(self.PLACES, text, NARRATED), "Library")
        self.assertIsNone(places.destination(self.PLACES, text))

    def test_walking_to_a_card_place(self):
        self.assertEqual(places.destination(self.PLACES, "I walk to the Grand Hall."), "Grand Hall")
        self.assertEqual(places.destination(self.PLACES, "I head into the archive."), "Library")
        self.assertEqual(places.destination(self.PLACES, "Eu vou para a Library."), "Library")
        self.assertEqual(places.destination(self.PLACES, "I leave the Library and enter the Grand Hall."), "Grand Hall")

    def test_talking_about_a_place_is_not_going(self):
        for text in ('"Let us go to the Library."', "I wonder about the Library.", "I don't go to the Library.",
                     "I go to bed."):
            self.assertIsNone(places.destination(self.PLACES, text), text)

    def test_a_fight_sets_the_mood(self):
        self.assertEqual(jukebox.scene_mood("They sit and drink.", fighting=True), "combat")
        self.assertEqual(jukebox.scene_mood("The tavern smells of ale.", fighting=False), "tavern")
        self.assertEqual(jukebox.scene_mood("Yes.", fighting=False), "")


class WorldGameTests(unittest.IsolatedAsyncioTestCase):
    async def test_code_moves_the_clock_place_and_appointments_and_undo_takes_them_back(self):
        from tests.test_core import FakeLLM, collect, make_services, new_game
        llm = FakeLLM()
        s = make_services(llm)
        s.settings.update({"tracker_skip": False})
        cid = new_game(s, calendar={"enabled": True, "preset": "earth"}, places=[{"name": "Library"}])
        before = s.conversations.get_state(cid)
        llm.reply = '"The exam is on Friday," she says.'
        llm.analysis = {"location": "Moon", "scene_mood": "sad", "minutes_passed": 700}
        await collect(s.engine.send(cid, "I walk to the Library."))
        st = s.conversations.get_state(cid)
        self.assertEqual(st["location"], "Library")
        self.assertEqual(st["clock"]["minutes"], 30)
        self.assertEqual(len(st["events"]), 1)
        changes = s.conversations.list_messages(cid)[-1]["meta"]["changes"]
        self.assertTrue(any(x.startswith("Appointment:") for x in changes), changes)
        asked = [schema for _, schema in llm.chat_calls if schema and "memories" in schema["properties"]][-1]
        for key in ("minutes_passed", "appointments", "scene_mood", "location"):
            self.assertNotIn(key, asked["properties"])
        s.engine.undo(cid)
        after = s.conversations.get_state(cid)
        self.assertEqual((after.get("events"), after.get("location")), (before.get("events"), before.get("location")))


    async def test_leaving_without_naming_a_listed_place_lets_the_tracker_say_where(self):
        from tests.test_core import FakeLLM, collect, make_services, new_game
        llm = FakeLLM()
        s = make_services(llm)
        s.settings.update({"tracker_skip": False})
        cid = new_game(s, places=[{"name": "Library"}])
        await collect(s.engine.send(cid, "I walk to the Library."))
        llm.reply = "You push the doors open and the north road stretches ahead."
        llm.analysis = {"location": "North road"}
        await collect(s.engine.send(cid, "I get up and walk away."))
        self.assertEqual(s.conversations.get_state(cid)["location"], "North road")

    def test_walking_away_makes_the_tracker_ask_where(self):
        from app import signals
        for text in ("I walk away.", "I go upstairs.", "Eu levanto e vou embora.", "Subo pela escada."):
            self.assertIn("location", signals.questions([(text, "Nobody stops you.")], []), text)


class LootTests(unittest.IsolatedAsyncioTestCase):
    def test_tags_are_read_and_removed(self):
        text, got = loot.take_tags("Here.\n[[give: 2x Healing potion]]\n[[take: Torch]]\n[[gold: -3]]\n[[dar: Chave x3]]")
        self.assertEqual(text, "Here.")
        self.assertEqual(got["gold_change"], -3)
        self.assertEqual(got["inventory_add"], [{"name": "Healing potion", "qty": 2}, {"name": "Chave", "qty": 3}])
        self.assertEqual(got["inventory_remove"], [{"name": "Torch", "qty": 1}])
        self.assertEqual(loot.take_tags("A [[gold: lots]] day [[show: A | B]].")[1]["gold_change"], 0)

    async def test_a_tag_changes_the_bag_and_undo_takes_it_back(self):
        from tests.test_core import FakeLLM, collect, make_services, new_game
        llm = FakeLLM()
        s = make_services(llm)
        cid = new_game(s)
        gold = s.conversations.get_state(cid)["gold"]
        llm.reply = "He hands you a key and your pay. [[give: Rusty key]] [[gold: +5]]"
        llm.analysis = {"gold_change": 100, "inventory_add": [{"name": "Crown", "qty": 1}]}  # no longer the model's job
        await collect(s.engine.send(cid, "I deliver the letter."))
        st = s.conversations.get_state(cid)
        self.assertEqual(st["gold"], gold + 5)
        names = [i["name"] for i in st["inventory"]]
        self.assertIn("Rusty key", names)
        self.assertNotIn("Crown", names)
        last = s.conversations.list_messages(cid)[-1]
        self.assertNotIn("[[", last["content"])
        self.assertIn("Item +1 Rusty key", last["meta"]["changes"])
        self.assertIn("[[give:", "\n".join(m["content"] for m in llm.stream_calls[-1]))
        schema = [x for _, x in llm.chat_calls if x and "memories" in x["properties"]][-1]
        self.assertNotIn("gold_change", schema["properties"])
        s.engine.undo(cid)
        self.assertEqual(s.conversations.get_state(cid)["gold"], gold)

    async def test_roleplay_cards_never_touch_the_bag(self):
        from tests.test_core import FakeLLM, collect, make_services, new_game
        llm = FakeLLM()
        s = make_services(llm)
        cid = new_game(s, kind="roleplay", features={"tracker": "lite"})
        gold = s.conversations.get_state(cid)["gold"]
        llm.reply = "Take it. [[gold: +5]]"
        await collect(s.engine.send(cid, "Hello."))
        self.assertEqual(s.conversations.get_state(cid)["gold"], gold)
        self.assertNotIn("[[", s.conversations.list_messages(cid)[-1]["content"])


class GuardTests(unittest.IsolatedAsyncioTestCase):
    def test_wrong_day_amount_and_hidden_speaker(self):
        got = guard.warnings('"It\'s Friday," Kael says. You have 50 gold. 3 Mana left.', today="Monday",
                             weekdays=["Monday", "Friday"], amounts={"gold": 12, "Mana": 3}, hidden=["Kael Voss"])
        self.assertEqual(got, ["Wrong day: the story says Friday, today is Monday",
                               "Wrong amount: the story says 50 gold, you have 12",
                               "Not here: Kael Voss speaks, but you hid them from the scene"])

    def test_nothing_wrong_nothing_said(self):
        self.assertEqual(guard.warnings("Today is Monday. You have 12 gold. It costs 50 gold. Kael is gone.", today="Monday",
                                        weekdays=["Monday"], amounts={"gold": 12}, hidden=["Kael"]), [])

    async def test_the_warning_shows_under_the_reply(self):
        from tests.test_core import FakeLLM, collect, make_services, new_game
        llm = FakeLLM()
        s = make_services(llm)
        cid = new_game(s, calendar={"enabled": True, "preset": "earth"})
        llm.reply = "Today is Sunday, she says."
        await collect(s.engine.send(cid, "What day is it?"))
        self.assertEqual(s.conversations.list_messages(cid)[-1]["meta"]["guard_warnings"],
                         ["Wrong day: the story says Sunday, today is Monday"])


if __name__ == "__main__":
    unittest.main()
