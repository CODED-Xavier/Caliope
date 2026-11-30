"""Code measures the fight (M6 piece 3, part 1): the gap, the Challenging style and its block in the GM notes."""
import copy
import random
import unittest

from app import cardstats, combat, fights
from app.state import normalize_state
from tests.test_core import FakeLLM, collect, make_services, new_game

GRADES = ["D-", "D", "D+", "C-", "C", "C+", "B-", "B", "B+", "A-", "A", "A+", "S-", "S", "S+"]
SWORD = ["Beginner", "Expert (Low)", "Expert (Mid)", "Expert (Supreme)", "Master (Initiate)", "Master (Adept)", "Master (Apex)"]
CIRCLES = [f"{i}-Circle" for i in range(1, 10)]
BODY_TIER = dict(zip(SWORD, ["D", "C-", "C", "C+", "B-", "B", "B+"]))
MANA_TIER = dict(zip(CIRCLES, ["D-", "D", "C-", "C", "C+", "B", "B+", "A", "S"]))
STATS = cardstats.normalize({"stats": [
    {"name": "Magic", "min": 1, "max": 10, "default": 1},
    {"name": "Martial", "min": 1, "max": 10, "default": 1},
    {"name": "Body", "kind": "ladder", "rungs": GRADES, "group": "status", "per_tier": BODY_TIER,
     "levels": [{"name": "Trained", "from": "D-", "to": "D+", "prompt": "an ordinary trained body"},
                {"name": "Iron", "from": "B-", "to": "B+", "prompt": "a body that shrugs off steel"}]},
    {"name": "Mana", "kind": "ladder", "rungs": GRADES, "group": "status", "per_tier": MANA_TIER},
    {"name": "Sword", "kind": "ladder", "rungs": SWORD, "group": "tier"},
    {"name": "Magic tier", "kind": "ladder", "rungs": CIRCLES, "group": "tier"}]})

TEMPLATE = """INFO
Tier: [Tier]
Attributes (1-10): Magic [1-10] | Martial [1-10]
Stats:
- Body: [Grade] [[X]/100]
- Mana: [Grade] [[X]/100]"""


def card(style="challenging", **area):
    stats = copy.deepcopy(STATS)
    stats["combat"] = {"style": style, **area}
    return {"card_stats": cardstats.normalize(stats), "information": {"post_history": "Rules.\n\n" + TEMPLATE}}


def npc(name, description):
    return {"name": name, "description": description}


def sheet(tier="Sword: Beginner", body="D [0/100]", mana="D- [0/100]", martial="3", magic="3"):
    return {"card_status": {"Tier": tier, "Body": body, "Mana": mana, "Martial": martial, "Magic": magic}, "player": {"name": "Kai"}}


PEERS = [npc("Lilia Valenheart", "A 1st-year, Beginner. Red hair.")]
ABOVE = [npc("Lilia Valenheart", "A 1st-year knight, Expert (Mid).")]          # against a Beginner: far above
EDGE = [npc("Lilia Valenheart", "Expert (Low).")]                              # one rank up: advantage / far above
GOD = [npc("Carne", "Imperial Guard Commander, Master (Apex).")]


def fight_of(state):
    return state.get("fight") or {}


class AreaTests(unittest.TestCase):
    def test_a_card_without_combat_keeps_its_stats_as_they_were(self):
        self.assertNotIn("combat", STATS)
        self.assertEqual(combat.style(card(style="free"), {}), "free")
        self.assertEqual(combat.style({"card_stats": {}}, {"fight_style": "challenging"}), "free")

    def test_the_game_style_wins_over_the_card(self):
        self.assertEqual(combat.style(card(style="free"), {"fight_style": "challenging"}), "challenging")
        self.assertEqual(combat.style(card(), {"fight_style": "free"}), "free")

    def test_the_first_guess_links_grades_tiers_and_talents(self):
        axes = combat.area(STATS)["axes"]
        self.assertEqual(axes["strength"], [{"stat": "Body", "tier": "Sword", "talent": "Martial", "magic": False},
                                            {"stat": "Mana", "tier": "Magic tier", "talent": "Magic", "magic": True}])
        self.assertEqual([s["stat"] for s in axes["speed"]], ["Body"])
        self.assertEqual([s["stat"] for s in axes["durability"]], ["Body"])

    def test_the_area_written_on_the_card_survives_normalize_and_merge(self):
        c = card(strain_name="Ether Burn", held_rules=["Combat Spectrums"],
                 axes={"strength": [{"stat": "body", "tier": "Sword"}, {"stat": "Nothing"}]})["card_stats"]
        self.assertEqual(c["combat"]["axes"]["strength"], [{"stat": "Body", "tier": "Sword", "talent": "", "magic": False}])
        self.assertEqual(cardstats.merge(c, {})["combat"], c["combat"])
        self.assertEqual(cardstats.normalize(c), c)

    def test_the_style_and_the_values_survive_a_sheet_edit(self):
        state = normalize_state({"fight_style": "challenging", "fight_values": {"Lilia": {"Sword": "Beginner"}}})
        self.assertEqual(state["fight_style"], "challenging")
        self.assertEqual(state["fight_values"]["Lilia"]["Sword"], "Beginner")


class GapTests(unittest.TestCase):
    """The design's examples on the per_tier of a card."""

    def level(self, mine: dict, theirs: dict) -> str:
        c = card()
        me = combat.fill_grades(c["card_stats"], mine)
        them = combat.fill_grades(c["card_stats"], theirs)
        return combat.compare(c["card_stats"], me, them)["strength"]["level"]

    def test_the_edges_of_the_levels(self):
        self.assertEqual([combat.level_of_gap(g) for g in (0, 0.5, 1, 2.5, 3, 5.5, 6, 9, -4)],
                         ["equal", "equal", "advantage", "advantage", "far", "far", "absolute", "absolute", "equal"])

    def test_one_circle_is_advantage(self):
        self.assertEqual(self.level({"Magic tier": "3-Circle"}, {"Magic tier": "4-Circle"}), "advantage")

    def test_a_sword_realm_or_three_circles_is_far_above(self):
        self.assertEqual(self.level({"Sword": "Expert (Low)"}, {"Sword": "Master (Initiate)"}), "far")
        self.assertEqual(self.level({"Magic tier": "3-Circle"}, {"Magic tier": "6-Circle"}), "far")

    def test_two_realms_is_absolute(self):
        self.assertEqual(self.level({"Sword": "Beginner"}, {"Sword": "Master (Initiate)"}), "absolute")

    def test_a_trained_lower_tier_can_outdo_a_higher_one(self):
        got = self.level({"Sword": "Expert (Low)", "Body": "B"}, {"Sword": "Expert (Mid)"})
        self.assertEqual(got, "equal")

    def test_a_talent_gap_of_four_adds_one(self):
        base = {"Sword": "Beginner", "Body": "D"}
        self.assertEqual(self.level({**base, "Martial": "6"}, {**base, "Martial": "9"}), "equal")
        self.assertEqual(self.level({**base, "Martial": "5"}, {**base, "Martial": "9"}), "advantage")

    def test_nothing_found_counts_as_equal_and_unknown(self):
        c = card()
        row = combat.compare(c["card_stats"], {"Body": "D"}, {})["strength"]
        self.assertEqual((row["level"], row["known"]), ("equal", False))

    def test_values_are_read_from_a_description_and_the_sheet(self):
        stats = card()["card_stats"]
        self.assertEqual(combat.read_values(stats, "Knight, Expert Mid. A 4-Circle mage. Martial: 8"),
                         {"Sword": "Expert (Mid)", "Magic tier": "4-Circle", "Martial": "8"})
        mine = combat.player_values(stats, sheet(tier="Sword: Expert (Low); Magic tier: 2-Circle", body="C+ [10/100]"))
        self.assertEqual((mine["Body"], mine["Sword"], mine["Magic tier"], mine["Martial"]),
                         ("C+", "Expert (Low)", "2-Circle", "3"))


class AttackTests(unittest.TestCase):
    def test_attacks_are_seen(self):
        for text in ("I attack Lilia.", "I step in and slash at Lilia's guard.", "*lunges at Lilia*", "I punch her.",
                     "Eu ataco a Lilia.", "Dou um soco em Lilia."):
            self.assertTrue(combat.read_message(text, started=False)["attack"], text)

    def test_mere_mentions_are_not_attacks(self):
        for text in ("I admire her sword.", "I watch her attack the dummy.", "I will not attack you, Lilia.",
                     'I say "I could strike you down", smiling.', "I strike up a conversation with Lilia.",
                     "I cut the bread for Lilia.", "Não ataco a Lilia.", "Should I attack Lilia?",
                     "If I attack Lilia, I lose.", "I shoot Lilia a glance.", "I hit on Lilia.",
                     "I slam the door while Lilia waits.", "I hit the books with Lilia.", "I strike a pose for Lilia.",
                     "I crush the herbs for Lilia."):
            self.assertFalse(combat.read_message(text, started=False)["attack"], text)

    def test_moving_in_a_circle_is_not_magic(self):
        for text in ("I circle around her and slash.", "I slash near the castle."):
            self.assertFalse(combat.read_message(text, started=True)["magic"], text)
        self.assertTrue(combat.read_message("I attack with a 3-Circle spell.", started=True)["magic"])

    def test_a_title_does_not_hide_the_name(self):
        people = [npc("Professor Elena", ""), npc("Duke Aldren Vale", "")]
        self.assertEqual(combat.named_opponent("I attack Elena.", people), "Professor Elena")
        self.assertEqual(combat.named_opponent("I attack Aldren.", people), "Duke Aldren Vale")
        self.assertEqual(combat.named_opponent("I ask the professor, then attack.", people), "")

    def test_the_other_words(self):
        got = combat.read_message("I feint left and swing with everything I have!", started=True)
        self.assertTrue(got["trick"] and got["all_out"] and got["attack"] and not got["holding_back"])
        self.assertTrue(combat.read_message("[Crimson Fang]", started=True)["technique"])
        self.assertTrue(combat.read_message("I strike, holding back.", started=True)["holding_back"])
        got = combat.read_message("I strike, no holding back.", started=True)
        self.assertEqual((got["all_out"], got["holding_back"]), (True, False))
        self.assertTrue(combat.read_message("I yield.", started=True)["quit"])
        self.assertFalse(combat.read_message("I will never yield!", started=True)["quit"])
        self.assertTrue(combat.read_message("[Override: my blade lands]", started=True)["override"])
        self.assertFalse(combat.read_message("[Override: my aura awakens]", started=True)["override"])
        self.assertTrue(combat.read_message("I cast a fireball.", started=True)["magic"])


class TurnTests(unittest.TestCase):
    def setUp(self):
        self.card, self.state = card(), sheet()

    def say(self, text, npcs=ABOVE):
        combat.turn(self.card, self.state, npcs, text)
        return fight_of(self.state)

    def test_an_attack_naming_a_character_starts_the_fight(self):
        self.assertFalse(self.say("I admire Lilia's sword.").get("active"))
        self.assertFalse(self.say("I attack the training dummy.").get("active"))
        f = self.say("I attack Lilia.")
        self.assertEqual((f["active"], f["opponent"], f["exchanges"]), (True, "Lilia Valenheart", 1))
        self.assertEqual(self.state["fight_values"]["Lilia Valenheart"]["Sword"], "Expert (Mid)")

    def test_free_does_nothing(self):
        self.card = card(style="free")
        before = copy.deepcopy(self.state)
        self.say("I attack Lilia.")
        self.assertEqual(self.state, before)

    def test_equal_fighters_land_every_direct_attack(self):
        f = self.say("I attack Lilia.", PEERS)
        self.assertEqual((f["verdict"]["hit"], f["opening"], f["need"], f["minimum"]), ("lands", 0, 1, 3))

    def test_the_opening_builds_with_direct_attacks(self):
        f = self.say("I attack Lilia.", EDGE)
        self.assertEqual((f["need"], f["opening"], f["verdict"]["hit"]), (3, 1, "blocked"))
        self.assertEqual(self.say("I slash again.", EDGE)["opening"], 2)
        f = self.say("I thrust.", EDGE)
        self.assertEqual((f["verdict"]["hit"], f["opening"]), ("lands", 0))

    def test_far_above_only_a_technique_or_trick_builds(self):
        f = self.say("I attack Lilia.")
        self.assertEqual((f["need"], f["minimum"], f["opening"]), (5, 5, 0))
        self.assertEqual(self.say("I feint high.")["opening"], 2)
        self.assertEqual(self.say("I slash.")["opening"], 2)
        f = self.say("[Moon Cut] with everything I have!")
        self.assertEqual((f["opening"], f["strain"], f["verdict"]["hit"]), (0, 1, "lands"))  # 2 + 2 + 1

    def test_no_attack_changes_nothing(self):
        self.say("I attack Lilia.", EDGE)
        f = self.say("I step back and talk.", EDGE)
        self.assertEqual((f["opening"], f["verdict"]["hit"]), (1, ""))

    def test_absolute_never_opens(self):
        for text in ("I attack Carne.", "I feint with everything I have!", "[Moon Cut]"):
            f = self.say(text, GOD)
            self.assertEqual((f["verdict"]["hit"], f["opening"], f["minimum"]), ("blocked", 0, 0))

    def test_override_lands_whatever_the_gap(self):
        f = self.say("I attack Carne. [Override: my blade hits]", GOD)
        self.assertEqual(f["verdict"]["hit"], "lands")

    def test_three_strain_tires_once_and_holding_back_lowers_it(self):
        for _ in range(2):
            f = self.say("I attack Lilia with everything I have!", PEERS)
        self.assertEqual((f["strain"], f.get("tired")), (2, False))
        self.assertEqual(self.say("I jab, holding back.", PEERS)["strain"], 1)
        self.say("I attack with everything I have!", PEERS)
        f = self.say("I attack with everything I have!", PEERS)
        self.assertEqual((f["strain"], f["tired"]), (3, True))
        row = combat.compare(self.card["card_stats"], combat.player_values(self.card["card_stats"], self.state, tired=True),
                             {"Body": "D"})["strength"]
        self.assertEqual(row["gap"], 1)  # every grade of the player is one step lower
        f = self.say("I hold back and slash.", PEERS)
        self.assertTrue(f["tired"])
        self.assertEqual(f["need"], 3)

    def test_the_fight_cannot_end_before_the_minimum(self):
        self.say("I attack Lilia.", EDGE)
        self.assertFalse(combat.may_end(self.card, self.state))
        self.say("I slash.", EDGE)
        self.say("I slash.", EDGE)
        self.assertTrue(combat.may_end(self.card, self.state))

    def test_yielding_or_absolute_lets_it_end(self):
        self.say("I attack Lilia.")
        self.say("I yield.")
        self.assertTrue(combat.may_end(self.card, self.state))
        self.state = sheet()
        self.say("I attack Carne.", GOD)
        self.assertTrue(combat.may_end(self.card, self.state))

    def test_attacking_again_after_yielding_takes_the_yield_back(self):
        self.say("I attack Lilia.")
        self.say("I yield.")
        self.assertTrue(self.say("We talk.")["released"])
        self.assertFalse(self.say("[Moon Cut]")["released"])

    def test_a_quiet_fight_fades(self):
        self.say("I attack Lilia.")
        for _ in range(fights.QUIET_LIMIT):
            self.say("We talk about dinner.")
        self.assertFalse(fight_of(self.state)["active"])


class BlockTests(unittest.TestCase):
    def test_no_fight_and_free_say_nothing(self):
        c, state = card(), sheet()
        self.assertEqual(combat.prompt_text(c, state, ABOVE), "")
        combat.turn(c, state, ABOVE, "I attack Lilia.")
        state["fight_style"] = "free"
        self.assertEqual(combat.prompt_text(c, state, ABOVE), "")

    def test_levels_exchange_verdict_and_level_prompts(self):
        c = card(strain_name="Ether Burn", sentences={"strength": {"far": "Your blows bounce off."}})
        state = sheet()
        combat.turn(c, state, ABOVE, "I attack Lilia.")
        text = combat.prompt_text(c, state, ABOVE)
        for words in ("Lilia Valenheart", "Exchange 1 of at least 5", "Strength: the opponent is far above", "BLOCKED",
                      "Your blows bounce off.", "an ordinary trained body", "[[fight end:"):
            self.assertIn(words, text)
        self.assertNotIn("gap", text.lower())
        self.assertNotIn("a body that shrugs off steel", text)  # only the current level
        self.assertNotIn("Ether Burn", text)
        state["fight"]["tired"] = True
        self.assertIn("Ether Burn", combat.prompt_text(c, state, ABOVE))

    def test_the_minimum_told_is_the_one_enforced(self):
        c, state = card(), sheet()
        for _ in range(3):  # equal fighters; the third all-out attack tires the player (now one step below)
            combat.turn(c, state, PEERS, "I attack Lilia with everything I have!")
        self.assertIn(f"of at least {state['fight']['minimum']}.", combat.prompt_text(c, state, PEERS))

    def test_a_hit_says_how_bad_it_is(self):
        c, state = card(), sheet(tier="Sword: Master (Apex)", body="B+ [0/100]")
        combat.turn(c, state, PEERS, "I attack Lilia.")
        self.assertIn("LANDS: critical", combat.prompt_text(c, state, PEERS))
        self.assertIn("the player has the edge", combat.prompt_text(c, state, PEERS))

    def test_held_rule_sets(self):
        c = card(held_rules=["Combat Spectrums"])
        self.assertEqual(combat.held_rules(c, {}), {"combat spectrums"})
        self.assertEqual(combat.held_rules(c, {"fight_style": "free"}), set())


class Die(random.Random):
    """A roller that gives the numbers it is told to, in order."""

    def __init__(self, *rolls):
        super().__init__(1)
        self.rolls = list(rolls)

    def randint(self, a, b):
        return self.rolls.pop(0)


class DiceTests(unittest.TestCase):
    def setUp(self):
        self.card, self.state = card("dice"), sheet()

    def say(self, text, die=None, npcs=EDGE):
        combat.turn(self.card, self.state, npcs, text, die if die is not None else Die())
        return fight_of(self.state)

    def chance(self, text, npcs, started="I attack Lilia."):
        self.state = sheet()
        self.say(started, Die(100), npcs)
        return self.say(text, Die(100), npcs)["verdict"].get("chance")

    def test_the_chance_by_gap_and_the_bonuses(self):
        advantage = [npc("Lilia Valenheart", "Beginner. Body: D+")]
        for npcs, level, plain, trick, hard in ((PEERS, "equal", 65, 75, 75), (advantage, "advantage", 40, 50, 50)):
            self.assertEqual(combat.view(self.card, self._started(npcs), npcs)["fight"]["difficulty"], level)
            self.assertEqual(self.chance("I slash.", npcs), plain)
            self.assertEqual(self.chance("I feint.", npcs), trick)
            self.assertEqual(self.chance("[Moon Cut] at Lilia.", npcs), trick)
            self.assertEqual(self.chance("I feint and [Moon Cut].", npcs), trick)  # once
            self.assertEqual(self.chance("I slash with everything.", npcs), hard)
            self.assertEqual(self.chance("I feint with everything.", npcs), hard + 10)

    def _started(self, npcs):
        self.state = sheet()
        self.say("I attack Lilia.", Die(100), npcs)
        return self.state

    def test_far_above_still_needs_a_technique_or_a_trick(self):
        self.assertEqual(self.chance("I slash.", ABOVE, "Lilia, I attack you with a feint."), 0)
        self.assertEqual(self.chance("I slash with everything.", ABOVE, "I attack Lilia."), 0)
        self.assertEqual(self.state["fight"]["strain"], 0)  # nothing to strain for
        self.assertEqual(self.chance("I feint.", ABOVE), 25)
        self.assertEqual(self.chance("[Moon Cut] with everything.", ABOVE), 35)

    def test_absolute_has_no_chance(self):
        f = self.say("[Moon Cut] at Carne with everything.", Die(), GOD)  # no die is thrown
        self.assertEqual((f["verdict"]["hit"], f["verdict"]["chance"], f["strain"]), ("blocked", 0, 0))
        self.assertNotIn("roll", f["verdict"])

    def test_the_roll_decides_and_no_opening_builds(self):
        f = self.say("I attack Lilia.", Die(65), PEERS)
        self.assertEqual((f["verdict"]["hit"], f["verdict"]["roll"], f["verdict"]["chance"], f["opening"]),
                         ("lands", 65, 65, 0))
        f = self.say("I slash.", Die(66), PEERS)
        self.assertEqual((f["verdict"]["hit"], f["verdict"]["roll"], f["opening"]), ("blocked", 66, 0))

    def test_no_attack_no_die(self):
        self.say("I attack Lilia.", Die(1), PEERS)
        f = self.say("I raise my guard and defend.", Die(), PEERS)
        self.assertNotIn("roll", f["verdict"])
        self.assertNotIn("chance", f["verdict"])

    def test_override_lands_without_a_die(self):
        f = self.say("I attack Carne. [Override: my blade lands]", Die(), GOD)
        self.assertEqual(f["verdict"]["hit"], "lands")
        self.assertNotIn("roll", f["verdict"])

    def test_strain_minimum_and_the_block_work_as_in_challenging(self):
        for _ in range(3):
            f = self.say("I attack Lilia with everything.", Die(100), PEERS)
        self.assertEqual((f["strain"], f["tired"], f["minimum"], f["exchanges"]), (3, True, 3, 3))
        text = combat.prompt_text(self.card, self.state, PEERS)
        self.assertIn("BLOCKED", text)
        self.assertNotIn("100", text)  # the AI gets the verdict, not the numbers

    def test_a_seeded_roller_gives_the_same_fight(self):
        def play():
            self.state, die = sheet(), random.Random(7)
            return [self.say("I attack Lilia.", die, PEERS)["verdict"]["roll"] for _ in range(5)]

        self.assertEqual(play(), play())

    def test_challenging_never_rolls(self):
        self.card = card()
        f = self.say("I attack Lilia.", Die(), EDGE)
        self.assertEqual((f["opening"], f["verdict"]["hit"]), (1, "blocked"))
        self.assertNotIn("roll", f["verdict"])


class GameTests(unittest.IsolatedAsyncioTestCase):
    def _game(self, style="challenging", rules=(), fight_exp=None, **area):
        llm = FakeLLM()
        s = make_services(llm)
        books = []
        for name, text in rules:
            books.append(s.rulebooks.create_ruleset(name, text, "always")["id"])
        if fight_exp:
            book = s.rulebooks.create_ruleset("Fight EXP", "Fights are counted.", "fights")
            s.rulebooks.update(book["id"], fight_exp=fight_exp)
            books.append(book["id"])
        c = card(style, **area)
        cid = new_game(s, kind="roleplay", rulebooks=books, card_stats=c["card_stats"], information=c["information"],
                       npcs=[{**EDGE[0]}])
        st = s.conversations.get_state(cid)
        st["card_status"] = sheet()["card_status"]
        s.conversations.save_state(cid, st)
        return s, llm, cid

    @staticmethod
    def sent(llm) -> str:
        return "\n".join(m["content"] for m in llm.stream_calls[-1])

    async def say(self, s, cid, text):
        await collect(s.engine.send(cid, text))
        return fight_of(s.conversations.get_state(cid))

    async def test_the_block_goes_with_the_message_and_undo_takes_the_turn_back(self):
        s, llm, cid = self._game()
        await self.say(s, cid, "I attack Lilia.")
        self.assertIn("## This fight", self.sent(llm))
        self.assertIn("BLOCKED", self.sent(llm))
        f = await self.say(s, cid, "I slash.")
        self.assertEqual((f["opening"], f["exchanges"]), (2, 2))
        s.engine.undo(cid)
        f = fight_of(s.conversations.get_state(cid))
        self.assertEqual((f["opening"], f["exchanges"]), (1, 1))
        s.engine.undo(cid)
        self.assertFalse(fight_of(s.conversations.get_state(cid)).get("active"))

    async def test_regenerate_keeps_the_turn_and_resend_counts_the_new_words(self):
        s, llm, cid = self._game()
        await self.say(s, cid, "I attack Lilia.")
        await collect(s.engine.regenerate(cid))
        self.assertEqual(fight_of(s.conversations.get_state(cid))["opening"], 1)
        mine = [m for m in s.conversations.list_messages(cid) if m["role"] == "user"][-1]
        await collect(s.engine.resend(cid, mine["id"], "[Moon Cut] at Lilia."))
        self.assertEqual(fight_of(s.conversations.get_state(cid))["opening"], 2)
        mine = [m for m in s.conversations.list_messages(cid) if m["role"] == "user"][-1]
        await collect(s.engine.resend(cid, mine["id"], "I wave at Lilia."))
        self.assertFalse(fight_of(s.conversations.get_state(cid)).get("active"))

    async def test_resend_of_a_quiet_message_can_start_a_fight_and_be_undone(self):
        s, llm, cid = self._game()
        await self.say(s, cid, "Hello, Lilia.")
        mine = [m for m in s.conversations.list_messages(cid) if m["role"] == "user"][-1]
        await collect(s.engine.resend(cid, mine["id"], "I attack Lilia."))
        self.assertTrue(fight_of(s.conversations.get_state(cid))["active"])
        s.engine.undo(cid)
        self.assertFalse(fight_of(s.conversations.get_state(cid)).get("active"))

    async def test_an_early_end_tag_is_ignored_and_never_shown(self):
        s, llm, cid = self._game()
        llm.reply = "She yields at once.\n[[fight end: won]]"
        self.assertTrue((await self.say(s, cid, "I attack Lilia."))["active"])
        last = s.conversations.list_messages(cid)[-1]
        self.assertNotIn("[[", last["content"])
        self.assertNotIn("fight_lines", last["meta"])
        self.assertTrue((await self.say(s, cid, "I slash."))["active"])
        self.assertFalse((await self.say(s, cid, "I thrust.")).get("active"))
        self.assertNotIn("fight_lines", s.conversations.list_messages(cid)[-1]["meta"])

    async def test_with_fight_exp_the_end_waits_for_the_minimum_then_pays(self):
        s, llm, cid = self._game(fight_exp=fights.LUMENCIA)
        llm.reply = "She lunges.\n[[fight: Lilia | battle]]"
        f = await self.say(s, cid, "I attack Lilia.")
        self.assertEqual((f["kind"], f["exchanges"]), ("battle", 1))
        llm.reply = "Done.\n[[fight end: won | Body]]"
        await self.say(s, cid, "I slash.")
        self.assertEqual(s.conversations.get_state(cid)["card_status"]["Body"], "D [0/100]")
        f = await self.say(s, cid, "I thrust.")
        self.assertFalse(f["active"])
        self.assertNotEqual(s.conversations.get_state(cid)["card_status"]["Body"], "D [0/100]")

    async def test_dice_undo_regenerate_and_resend(self):
        s, llm, cid = self._game(style="dice", held_rules=["Combat Spectrums"])
        s.engine.rng = Die(100, 1, 2)

        def verdict():
            return fight_of(s.conversations.get_state(cid))["verdict"]

        await self.say(s, cid, "I attack Lilia.")
        self.assertEqual((verdict()["roll"], verdict()["hit"]), (100, "blocked"))
        self.assertIn("BLOCKED", self.sent(llm))
        await self.say(s, cid, "I slash.")
        self.assertEqual(verdict()["roll"], 1)
        await collect(s.engine.regenerate(cid))  # the same die: only the words are written again
        self.assertEqual(verdict()["roll"], 1)
        self.assertEqual(s.engine.rng.rolls, [2])
        mine = [m for m in s.conversations.list_messages(cid) if m["role"] == "user"][-1]
        await collect(s.engine.resend(cid, mine["id"], "I thrust."))  # sent again: a new die
        self.assertEqual((verdict()["roll"], fight_of(s.conversations.get_state(cid))["exchanges"]), (2, 2))
        s.engine.undo(cid)
        self.assertEqual((verdict()["roll"], fight_of(s.conversations.get_state(cid))["exchanges"]), (100, 1))
        first = [m for m in s.conversations.list_messages(cid) if m["role"] == "user"][-1]
        s.engine.rewind(cid, first["id"], inclusive=True)
        self.assertFalse(fight_of(s.conversations.get_state(cid)).get("active"))

    async def test_held_rules_are_not_sent_while_challenging(self):
        rules = [("Combat Spectrums", "Judge the gap on three scales.")]
        s, llm, cid = self._game(rules=rules, held_rules=["Combat Spectrums"])
        await self.say(s, cid, "I look around.")
        self.assertNotIn("Judge the gap", self.sent(llm))
        st = s.conversations.get_state(cid)
        st["fight_style"] = "free"
        s.conversations.save_state(cid, st)
        await self.say(s, cid, "I look around.")
        self.assertIn("Judge the gap", self.sent(llm))

    async def test_switching_the_style_mid_fight_takes_effect_next_turn(self):
        s, llm, cid = self._game(style="free")
        await self.say(s, cid, "I attack Lilia.")
        st = s.conversations.get_state(cid)
        st["fight_style"] = "challenging"
        s.conversations.save_state(cid, st)
        await self.say(s, cid, "I attack Lilia.")
        self.assertIn("## This fight", self.sent(llm))

    async def test_free_and_a_card_without_stats_send_the_prompt_of_today(self):
        async def prompt(card_stats, style=None):
            llm = FakeLLM()
            s = make_services(llm)
            cid = new_game(s, kind="roleplay", card_stats=card_stats, information=card()["information"], npcs=[{**EDGE[0]}],
                           features={"appearance_hints": False})
            if style:
                st = s.conversations.get_state(cid)
                st["fight_style"] = style
                s.conversations.save_state(cid, st)
            await collect(s.engine.send(cid, "I attack Lilia."))
            await collect(s.engine.send(cid, "I slash."))
            state = s.conversations.get_state(cid)
            self.assertNotIn("fight", state)
            return llm.stream_calls[-1]

        today = await prompt({})
        self.assertEqual(await prompt({}, style="challenging"), today)
        self.assertEqual(await prompt(card("free")["card_stats"]), today)
        self.assertEqual(await prompt(STATS), today)


if __name__ == "__main__":
    unittest.main()
