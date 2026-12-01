"""/places and the map's list: answered by code; a hidden place shows only after the story names it."""
import unittest

from app import cardextras, places
from tests.test_core import FakeLLM, collect, make_services, new_game

PLACES = [{"name": "Dining Room"}, {"name": "Hidden Vault", "aliases": ["Old Cellar"], "hidden": True}]


class KnownTests(unittest.TestCase):
    def test_hidden_is_kept_and_shows_once_named(self):
        got = places.normalize_places(PLACES)
        self.assertNotIn("hidden", got[0])
        self.assertTrue(got[1]["hidden"])
        self.assertEqual([p["name"] for p in places.known(got, ["A quiet day."], "")], ["Dining Room"])
        for texts, here in ((["She was called to the old cellar."], ""), ([], "Hidden Vault")):
            self.assertEqual(len(places.known(got, texts, here)), 2)

    def test_a_card_cannot_take_the_command(self):
        self.assertEqual(cardextras.normalize_commands([{"name": "places", "prompt": "x"}]), [])


class CommandTests(unittest.IsolatedAsyncioTestCase):
    async def test_the_app_answers_without_the_model(self):
        llm = FakeLLM()
        s = make_services(llm)
        cid = new_game(s, places=PLACES)
        await collect(s.engine.send(cid, "I walk to the Dining Room."))
        calls = len(llm.stream_calls)
        await collect(s.engine.send(cid, "/places"))
        answer = s.conversations.list_messages(cid)[-1]
        self.assertEqual(len(llm.stream_calls), calls)
        self.assertIn("Dining Room", answer["content"])
        self.assertIn("you are here", answer["content"])
        self.assertNotIn("Vault", answer["content"])  # its own list never reveals it either
        self.assertEqual([r["name"] for r in s.engine.places_now(cid)], ["Dining Room"])
        llm.reply = "A summons: report to the Hidden Vault."
        await collect(s.engine.send(cid, "I wait."))
        self.assertEqual([r["name"] for r in s.engine.places_now(cid)], ["Dining Room", "Hidden Vault"])

    async def test_again_it_is_still_the_app_that_answers(self):
        llm = FakeLLM()
        s = make_services(llm)
        cid = new_game(s, places=PLACES)
        await collect(s.engine.send(cid, "/places"))
        await collect(s.engine.regenerate(cid))
        mine = [m for m in s.conversations.list_messages(cid) if m["role"] == "user"][-1]
        await collect(s.engine.resend(cid, mine["id"], "/places"))
        self.assertEqual(len(llm.stream_calls), 0)
        self.assertEqual([m["content"] for m in s.conversations.list_messages(cid) if m["role"] == "user"], ["/places"])
        self.assertIn("Dining Room", s.conversations.list_messages(cid)[-1]["content"])


if __name__ == "__main__":
    unittest.main()
