"""Sheet by selection (M6 piece 2): the card's stats become lists on the card's own sheet, and zero rules apply."""
import unittest

from app import cardstats, fights
from app import statusbook as sb
from app.state import normalize_state
from tests.test_api_smoke import HAS_WEB, call
from tests.test_core import FakeLLM, make_services, new_game

TEMPLATE = """INFO
Tier: [Tier] | Rank: [Year/Title]
Attributes (1-10): Magic [1-10] | Martial [1-10]
Stats (D- to SSS+ | 100 EXP/Sub-Grade):
- Body: [Grade] [[X]/100]
- Mana: [Grade] [[X]/100]"""

GRADES = ["D-", "D", "D+"]
STATS = cardstats.normalize({"stats": [
    {"name": "magic", "min": 1, "max": 10, "default": 1},
    {"name": "Martial", "min": 1, "max": 10, "default": 1},
    {"name": "Body", "kind": "ladder", "rungs": GRADES, "group": "status"},
    {"name": "Mana", "kind": "ladder", "rungs": GRADES, "group": "status"},
    {"name": "Sword", "kind": "ladder", "rungs": ["Beginner", "Expert"], "group": "tier"},
    {"name": "Magic tier", "kind": "ladder", "rungs": ["1-Circle", "2-Circle"], "group": "tier"}],
    "zero_rules": [{"stat": "Magic", "set": "Martial", "value": 20, "lock": ["Magic tier", "Mana"]}]})

CARD = {"information": {"post_history": "Rules.\n\n" + TEMPLATE}, "card_stats": STATS, "starts": [{"id": "war", "name": "War"}]}


def fields(groups):
    return {f["key"]: f for g in groups for f in g["fields"]}


class FormTests(unittest.TestCase):
    def setUp(self):
        self.groups = sb.sheet_form(TEMPLATE)

    def test_no_stats_leaves_the_form_alone(self):
        self.assertEqual(cardstats.form(self.groups, {}), self.groups)
        self.assertEqual(cardstats.zero_effects({}, self.groups), [])

    def test_a_matched_field_gets_its_list(self):
        got = fields(cardstats.form(self.groups, STATS))
        self.assertEqual(got["Martial"]["options"], [str(i) for i in range(1, 11)])
        self.assertEqual(got["Martial"]["default"], "1")
        self.assertEqual((got["Body"]["options"], got["Body"]["default"]), (GRADES, "D-"))
        self.assertNotIn("options", got["Rank"])
        self.assertEqual(self.groups, sb.sheet_form(TEMPLATE))  # the form given is not changed

    def test_a_huge_range_stays_typed(self):
        wide = cardstats.normalize({"stats": [{"name": "Martial", "min": 0, "max": 99999}]})
        self.assertNotIn("options", fields(cardstats.form(self.groups, wide))["Martial"])

    def test_stats_without_a_field_go_into_the_group_field(self):
        got = fields(cardstats.form(self.groups, STATS))
        self.assertEqual(got["Tier"]["parts"], [{"name": "Sword", "options": ["Beginner", "Expert"]},
                                                {"name": "Magic tier", "options": ["1-Circle", "2-Circle"]}])

    def test_a_zero_rule_offers_zero_and_says_what_it_forces(self):
        self.assertEqual(fields(cardstats.form(self.groups, STATS))["Magic"]["options"][:2], ["0", "1"])
        self.assertEqual(cardstats.zero_effects(STATS, self.groups), [{
            "when": "Magic", "force": {"Magic": "0", "Martial": "20", "Mana": "D- [0/100]"},
            "drop": [{"field": "Tier", "stat": "Magic tier"}]}])

    def test_a_locked_tier_or_number_with_its_own_field(self):
        stats = cardstats.normalize({"stats": [{"name": "Magic"}, {"name": "Martial", "min": 1},
                                               {"name": "Rank", "kind": "ladder", "rungs": ["I", "II"], "group": "tier"}],
                                     "zero_rules": [{"stat": "Magic", "set": "Magic", "value": 0, "lock": ["Rank", "Martial"]}]})
        self.assertEqual(cardstats.zero_effects(stats, self.groups)[0]["force"], {"Magic": "0", "Rank": "None", "Martial": "1"})

    def test_a_stat_of_another_start_is_left_out(self):
        stats = cardstats.normalize({"stats": [{"name": "Martial", "starts": ["War"]}]})
        self.assertNotIn("options", fields(cardstats.form(self.groups, stats, "Peace"))["Martial"])
        self.assertIn("options", fields(cardstats.form(self.groups, stats, "War"))["Martial"])

    def test_a_rule_without_a_field_is_ignored(self):
        stats = cardstats.normalize({"stats": [{"name": "Luck"}, {"name": "Martial"}],
                                     "zero_rules": [{"stat": "Luck", "set": "Martial", "value": 20}]})
        self.assertEqual(cardstats.zero_effects(stats, self.groups), [])
        self.assertNotIn("options", fields(cardstats.form(self.groups, stats)).get("Rank"))


class StartSheetTests(unittest.TestCase):
    def test_the_start_screen_gets_the_lists_of_its_start(self):
        out = sb.start_sheet(CARD)
        self.assertIn("options", fields(out["groups"])["Magic"])
        self.assertEqual(out["zero"][0]["when"], "Magic")
        only_war = {**CARD, "card_stats": {"stats": [{"name": "Martial", "starts": ["War"]}]}}
        self.assertNotIn("options", fields(sb.start_sheet(only_war)["groups"])["Martial"])
        self.assertIn("options", fields(sb.start_sheet(only_war, "war")["groups"])["Martial"])

    def test_a_card_without_stats_is_as_before(self):
        out = sb.start_sheet({"information": CARD["information"]})
        self.assertEqual((out["groups"], out["zero"]), (sb.sheet_form(TEMPLATE, {}), []))

@unittest.skipUnless(HAS_WEB, "FastAPI is not installed here")
class SheetTabTests(unittest.IsolatedAsyncioTestCase):
    async def test_the_sheet_tab_gets_the_lists_too(self):
        from app import main
        s = make_services()
        main.app.state.svc, main.app.state.tasks = s, set()
        cid = new_game(s, information=CARD["information"], card_stats=STATS)
        status, body = await call(main.app, "GET", f"/api/conversations/{cid}")
        self.assertEqual(status, 200)
        self.assertEqual(fields(body["status_form"])["Magic"]["options"][0], "0")
        self.assertEqual(body["status_zero"][0]["when"], "Magic")

ZERO = {"Magic": "0", "Martial": "9", "Tier": "Magic tier: 2-Circle; Sword: Expert", "Body": "D [5/100]", "Mana": "D+ [40/100]"}


def start_game(s, values, **extra):
    base = s.conversations.get(new_game(s, information=CARD["information"], opening_message="Welcome.", **extra))
    card = s.scenarios.get(base["scenario_id"])
    return s.conversations.create(card, setup="app", card_status=values)["id"]


def locked_state():
    s = make_services()
    cid = start_game(s, ZERO, card_stats=STATS)
    return s, cid, s.conversations.get_state(cid)


class LockTests(unittest.IsolatedAsyncioTestCase):
    def test_a_zero_sets_and_locks_at_creation(self):
        s, cid, st = locked_state()
        sheet = st["card_status"]
        self.assertEqual((sheet["Martial"], sheet["Mana"], sheet["Tier"], sheet["Body"]),
                         ("20", "D- [0/100]", "Sword: Expert", "D [5/100]"))
        self.assertEqual(st["sheet_locks"], {"Magic": "0", "Martial": "20", "Mana": "D- [0/100]"})

    def test_the_tracker_cannot_change_a_locked_field(self):
        _, _, st = locked_state()
        self.assertEqual(sb.apply_changes(st, TEMPLATE, [{"field": "Mana", "value": "C [50/100]"},
                                                         {"field": "Martial", "value": "3"}]), [])
        self.assertEqual(st["card_status"]["Mana"], "D- [0/100]")

    def test_a_dropped_tier_does_not_come_back(self):
        _, _, st = locked_state()
        self.assertEqual(sb.apply_changes(st, TEMPLATE, [{"field": "Tier", "value": "Magic tier: 2-Circle; Sword: Expert"}]), [])
        sb.apply_changes(st, TEMPLATE, [{"field": "Tier", "value": "2-Circle"}])
        self.assertEqual(st["card_status"]["Tier"], "None")

    def test_the_ais_block_cannot_change_a_locked_field(self):
        _, _, st = locked_state()
        sb.harvest(st, TEMPLATE, """INFO
Tier: 1-Circle | Rank: 2nd
Attributes (1-10): Magic 4 | Martial 2
Stats (D- to SSS+ | 100 EXP/Sub-Grade):
- Body: D+ [10/100]
- Mana: B [10/100]""")
        sheet = st["card_status"]
        self.assertEqual((sheet["Magic"], sheet["Martial"], sheet["Mana"], sheet["Tier"], sheet["Body"]),
                         ("0", "20", "D- [0/100]", "None", "D+ [10/100]"))

    def test_a_locked_bar_earns_no_exp(self):
        _, _, st = locked_state()
        cfg = fights.normalize({**fights.LUMENCIA, "events": {"study": 10}})
        lines = fights.pay_events(cfg, st, [{"event": "study", "stat": "Mana"}, {"event": "study", "stat": "Body"}], 0)
        self.assertEqual([x.split()[0] for x in lines], ["Body"])
        fights.start(st, "Lilia", "spar")
        lines = fights.finish(cfg, st, "won", ["Mana", "Body"], day=0)
        self.assertFalse([x for x in lines if x.startswith("Mana")])
        self.assertEqual(st["card_status"]["Mana"], "D- [0/100]")

    def test_editing_the_zero_away_lifts_the_lock(self):
        s, cid, st = locked_state()
        st["card_status"]["Magic"] = "5"
        cardstats.enforce(s.conversations.get(cid)["scenario"], st)
        self.assertEqual((st.get("sheet_locks"), st.get("sheet_drops")), (None, None))
        self.assertTrue(sb.apply_changes(st, TEMPLATE, [{"field": "Mana", "value": "C [50/100]"}]))

    async def test_a_chat_sheet_with_a_zero_is_locked_too(self):
        class Reader(FakeLLM):
            async def chat(self, messages, **kw):
                return ('{"status": [{"field": "Magic", "value": "0"}, {"field": "Mana", "value": "B [0/100]"}]}')

        s = make_services(Reader())
        cid = new_game(s, information=CARD["information"], card_stats=STATS)
        st, got = await s.engine._sheet_from_text(cid, "Magic: 0, Mana: B", TEMPLATE)
        self.assertTrue(got)
        self.assertEqual(st["card_status"]["Mana"], "D- [0/100]")
        self.assertEqual(s.conversations.get_state(cid)["sheet_locks"]["Martial"], "20")

    def test_locks_survive_a_state_edit(self):
        _, _, st = locked_state()
        got = normalize_state(st)
        self.assertEqual((got["sheet_locks"], got["sheet_drops"]), (st["sheet_locks"], st["sheet_drops"]))

    def test_a_card_without_stats_has_no_locks(self):
        s = make_services()
        st = s.conversations.get_state(start_game(s, ZERO))
        self.assertNotIn("sheet_locks", st)
        self.assertEqual(st["card_status"]["Mana"], "D+ [40/100]")


if __name__ == "__main__":
    unittest.main()
