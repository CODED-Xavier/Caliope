"""Day numbers, the mission board, who a scene picture shows, and false Buy buttons."""
import json
import unittest

from app import canon, worldtime
from app.shop import find_offers
from tests.test_core import make_services, new_game
from tests.test_api_smoke import HAS_WEB, call

CALENDAR = {"enabled": True, "months": [{"name": "One", "days": 30}], "weekdays": ["A"], "hours_per_day": 24,
            "start": {"year": 1, "month": 1, "day": 1, "hour": 20, "minute": 0, "weekday": 0}}


class DayNumberTests(unittest.TestCase):
    def test_the_day_follows_the_calendars_own_midnight(self):
        evening_start = {"calendar": CALENDAR}
        self.assertEqual(worldtime.day_number(evening_start, {"clock": {"minutes": 0}}), 1)
        self.assertEqual(worldtime.day_number(evening_start, {"clock": {"minutes": 5 * 60}}), 2)  # 20:00 + 5 h
        self.assertEqual(worldtime.day_number({}, {"clock": {"minutes": 25 * 60}}), 2)  # no calendar: 24 h days
        self.assertEqual(worldtime.day_number({}, {}), 1)


class PictureNameTests(unittest.TestCase):
    names = ["Professor Hale", "Professor Quint", "Anna Vale", "Isa Vale", "Mira"]

    def test_a_title_or_a_shared_surname_is_not_a_person(self):
        self.assertEqual(canon.people_in("Professor Quint opens the door.", self.names), ["Professor Quint"])
        self.assertEqual(canon.people_in("The professor sighs at the Vale crest.", self.names), [])
        self.assertEqual(canon.people_in("Hale and Anna talk while Mira listens.", self.names),
                         ["Professor Hale", "Anna Vale", "Mira"])
        self.assertEqual(canon.people_in("A miracle!", self.names), [])


class OfferTests(unittest.TestCase):
    def test_money_that_is_not_for_sale_gets_no_buy_button(self):
        for line in ("The reward is 50 gold.", "He posts a bounty: 200 gold.", "Your debt: 30 gold.",
                     "The bounty on him is 90 gold.", "A recompensa: 40 moedas."):
            self.assertEqual(find_offers(line), [], line)
        self.assertEqual(find_offers("A lantern is 5 gold."), [{"item": "lantern", "price": 5}])


class FakeBoard:
    """The model takes a while to write the jobs; meanwhile the game goes on."""

    def __init__(self, svc, cid):
        self.svc, self.cid = svc, cid

    async def __call__(self, messages, json_schema=None, **kw):
        st = self.svc.conversations.get_state(self.cid)
        st["gold"] = 999
        self.svc.conversations.save_state(self.cid, st)
        return json.dumps({"jobs": [{"title": "Clear the cellar", "grade": "E", "pay": 10}]})


@unittest.skipUnless(HAS_WEB, "FastAPI is not installed here")
class BoardTests(unittest.IsolatedAsyncioTestCase):
    async def test_new_jobs_never_overwrite_what_changed_while_they_were_written(self):
        from app import main
        s = make_services()
        main.app.state.svc = s
        main.app.state.tasks = set()
        cid = new_game(s, kind="roleplay", systems={"board": {"name": "Board", "size": 3,
                                                        "grades": [{"grade": "E", "text": "easy", "pay": 10, "min_level": 0}]}})
        s.llm.chat = FakeBoard(s, cid)
        status, out = await call(main.app, "POST", f"/api/conversations/{cid}/systems", {"board": "new"})
        self.assertEqual(status, 200, out)
        self.assertEqual(s.conversations.get_state(cid)["gold"], 999)


if __name__ == "__main__":
    unittest.main()
