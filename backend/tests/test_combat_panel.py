"""M6 piece 3, part 2: what the side panel and the card editor ask the server for."""
import unittest

from app import combat
from tests.test_api_smoke import HAS_WEB, call
from tests.test_combat import EDGE, GOD, STATS, card, npc, sheet
from tests.test_core import FakeLLM, collect, make_services, new_game

SUNNIVA = GOD[0]["name"]


def fighting(npcs=EDGE, style="challenging"):
    c, state = card(style), sheet()
    combat.turn(c, state, npcs, "I attack Nadia.")
    return c, state


class ViewTests(unittest.TestCase):
    def test_a_card_without_stats_has_no_panel(self):
        self.assertEqual(combat.view({"card_stats": {}}, {}, []), {})

    def test_out_of_a_fight_only_the_style_is_shown(self):
        got = combat.view(card("free"), sheet(), EDGE)
        self.assertEqual((got["style"], got["styles"], got["fight"]), ("free", ["free", "challenging", "dice"], None))

    def test_a_dice_fight_shows_the_roll(self):
        c, state = fighting(style="dice")
        got = combat.view(c, state, EDGE)
        self.assertEqual(got["style"], "dice")
        self.assertTrue(got["fight"]["measured"])
        self.assertEqual(got["fight"]["verdict"], state["fight"]["verdict"])
        self.assertIn("chance", got["fight"]["verdict"])

    def test_the_fight_in_words_and_counts(self):
        c, state = fighting()
        f = combat.view(c, state, EDGE)["fight"]
        self.assertTrue(f["measured"])
        self.assertEqual([r["axis"] for r in f["levels"]], ["strength", "speed", "durability"])
        self.assertEqual((f["exchanges"], f["opening"], f["strain"], f["strain_limit"], f["tired"]), (1, 1, 0, 3, False))
        self.assertEqual((f["need"], f["minimum"]), (state["fight"]["need"], state["fight"]["minimum"]))
        self.assertEqual(f["verdict"]["hit"], "blocked")
        self.assertIn(f["difficulty"], ("advantage", "far"))
        rows = {v["name"]: v for v in f["values"]}
        self.assertEqual((rows["Sword"]["value"], rows["Body"]["value"], rows["Body"]["from_tier"]),
                         ("Expert (Low)", "", "C-"))
        self.assertIn("Expert (Mid)", rows["Sword"]["choices"])

    def test_nothing_found_is_unknown(self):
        c, state = fighting([npc("Nadia Ashcombe", "Red hair.")])
        f = combat.view(c, state, [])["fight"]
        self.assertTrue(all(not r["known"] for r in f["levels"]))
        self.assertTrue(all(v["value"] == "" and v["from_tier"] == "" for v in f["values"]))

    def test_looking_changes_nothing(self):
        c, state = fighting()
        del state["fight_values"]
        before = dict(state)
        combat.view(c, state, EDGE)
        self.assertEqual(state, before)

    def test_free_with_a_fight_open_shows_only_who(self):
        c, state = fighting()
        state["fight_style"] = "free"
        f = combat.view(c, state, EDGE)["fight"]
        self.assertEqual((f["measured"], f["opponent"]), (False, "Nadia Ashcombe"))
        self.assertNotIn("levels", f)


class EditTests(unittest.TestCase):
    def test_the_style(self):
        c, state = card("free"), sheet()
        combat.edit(c, state, [], {"action": "style", "style": "challenging"})
        self.assertEqual(state["fight_style"], "challenging")
        with self.assertRaises(ValueError):
            combat.edit(c, state, [], {"action": "style", "style": "brutal"})
        with self.assertRaises(ValueError):
            combat.edit({"card_stats": {}}, state, [], {"action": "style", "style": "free"})

    def test_another_opponent_starts_the_opening_again_and_keeps_the_strain(self):
        c, state = fighting()
        state["fight"].update(strain=2, exchanges=4)
        combat.edit(c, state, EDGE + GOD, {"action": "opponent", "name": SUNNIVA})
        f = state["fight"]
        self.assertEqual((f["opponent"], f["opening"], f["strain"], f["exchanges"], f["verdict"], f["need"], f["minimum"]),
                         (SUNNIVA, 0, 2, 4, {}, 0, 0))
        self.assertEqual(state["fight_values"][SUNNIVA]["Sword"], "Master (Apex)")
        with self.assertRaises(ValueError):
            combat.edit(c, state, EDGE, {"action": "opponent", "name": "Nobody"})

    def test_corrected_values_change_the_need_and_are_remembered(self):
        c, state = fighting()
        combat.edit(c, state, EDGE, {"action": "values", "values": {"Sword": "Master (Apex)"}})
        self.assertEqual((state["fight"]["need"], state["fight_values"]["Nadia Ashcombe"]["Sword"]),
                         (0, "Master (Apex)"))
        combat.edit(c, state, EDGE, {"action": "values", "values": {"Sword": "", "Martial": "5"}})
        self.assertEqual(state["fight_values"]["Nadia Ashcombe"], {"Martial": "5"})
        self.assertEqual(state["fight"]["need"], 1)
        for bad in ({"Sword": "Grandmaster"}, {"Wisdom": "3"}, {"Martial": "lots"}):
            with self.assertRaises(ValueError):
                combat.edit(c, state, EDGE, {"action": "values", "values": bad})

    def test_ending_the_fight_leaves_nothing_behind(self):
        c, state = fighting()
        combat.edit(c, state, EDGE, {"action": "end"})
        self.assertEqual(state["fight"], {"active": False})
        for change in ({"action": "end"}, {"action": "opponent", "name": "Nadia Ashcombe"},
                       {"action": "values", "values": {}}, {"action": "nonsense"}):
            with self.assertRaises(ValueError):
                combat.edit(c, state, EDGE, change)


@unittest.skipUnless(HAS_WEB, "FastAPI is not installed here")
class PanelApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from app import main
        self.app = main.app
        self.s = make_services(FakeLLM())
        main.app.state.svc = self.s
        main.app.state.tasks = set()
        c = card()
        self.cid = new_game(self.s, kind="roleplay", card_stats=c["card_stats"], information=c["information"],
                            npcs=[{**EDGE[0]}, {**GOD[0]}])
        st = self.s.conversations.get_state(self.cid)
        st["card_status"] = sheet()["card_status"]
        self.s.conversations.save_state(self.cid, st)
        self.url = f"/api/conversations/{self.cid}/fight"

    async def test_look_change_and_end(self):
        await collect(self.s.engine.send(self.cid, "I attack Nadia."))
        messages = len(self.s.conversations.list_messages(self.cid))
        status, got = await call(self.app, "GET", self.url)
        self.assertEqual((status, got["fight"]["opponent"]), (200, "Nadia Ashcombe"))
        self.assertIn(SUNNIVA, got["fight"]["opponents"])
        status, got = await call(self.app, "POST", self.url, {"action": "opponent", "name": SUNNIVA})
        self.assertEqual((status, got["fight"]["fight"]["opponent"]), (200, SUNNIVA))
        status, got = await call(self.app, "POST", self.url, {"action": "end"})
        self.assertEqual((status, got["fight"]["fight"], got["state"]["fight"]), (200, None, {"active": False}))
        self.assertEqual(len(self.s.conversations.list_messages(self.cid)), messages)  # nothing added to the story
        status, _ = await call(self.app, "POST", self.url, {"action": "end"})
        self.assertEqual(status, 400)

    async def test_the_style_and_corrections_survive_regenerate_and_undo(self):
        await collect(self.s.engine.send(self.cid, "I attack Nadia."))
        await call(self.app, "POST", self.url, {"action": "values", "values": {"Martial": "7"}})
        await call(self.app, "POST", self.url, {"action": "style", "style": "free"})
        await collect(self.s.engine.regenerate(self.cid))
        state = self.s.conversations.get_state(self.cid)
        self.assertEqual((state["fight_style"], state["fight_values"]["Nadia Ashcombe"]["Martial"]), ("free", "7"))
        self.s.engine.undo(self.cid)
        state = self.s.conversations.get_state(self.cid)
        self.assertEqual(state["fight_style"], "free")
        self.assertFalse((state.get("fight") or {}).get("active"))  # the fight itself is still taken back

    async def test_the_editor_gets_a_guess_and_saving_the_card_keeps_combat(self):
        written = {**STATS, "combat": {"style": "challenging", "strain_name": "Ether Burn"}}
        status, got = await call(self.app, "POST", "/api/card-stats/fight-guess", {"card_stats": written})
        self.assertEqual(status, 200)
        self.assertEqual(got["combat"]["axes"], combat.area(STATS)["axes"])  # the guess, not what was written
        self.assertEqual((got["combat"]["strain_name"], got["combat"]["words"]["tricks"]), ("", combat.WORDS["tricks"]))
        status, got = await call(self.app, "POST", "/api/card-stats/fight-guess", {"card_stats": {}})
        self.assertEqual((status, got["combat"]), (200, None))
        sc = self.s.scenarios.get(self.s.conversations.get(self.cid)["scenario_id"])
        typed = {**STATS, "combat": {"style": "challenging", "words": {"tricks": "feint, smoke"}, "held_rules": ["A, B"]}}
        self.s.scenarios.update(sc["id"], {**sc["data"], "card_stats": typed})
        kept = self.s.scenarios.get(sc["id"])["data"]["card_stats"]["combat"]
        self.assertEqual((kept["style"], kept["words"]["tricks"], kept["held_rules"]),
                         ("challenging", ["feint", "smoke"], ["A, B"]))


if __name__ == "__main__":
    unittest.main()
