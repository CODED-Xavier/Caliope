import copy
import unittest

from app import sheets, statusbook
from app.cards import resolve_features
from app.state import DEFAULT_STATE
from tests.test_core import make_services


class SheetLibraryTests(unittest.TestCase):
    def test_every_template_parses_and_fills_known_fields_from_the_game(self):
        st = copy.deepcopy(DEFAULT_STATE)
        st["player"].update(level=4, ac=15, **{"class": "Rogue"})
        st["player"]["stats"]["DEX"] = 17
        for t in sheets.library():
            self.assertTrue(statusbook.PLACEHOLDER.search(t["text"]), t["id"])
            self.assertTrue(statusbook.render(t["text"], st, []).strip(), t["id"])
        dnd = statusbook.render(sheets.by_id("dnd5e")["text"], st, [])
        self.assertIn("Level: 4", dnd)
        self.assertIn("AC: 15", dnd)
        self.assertIn("Class: Rogue", dnd)
        self.assertIn("DEX: 17", dnd)
        t20 = statusbook.render(sheets.by_id("tormenta20")["text"], st, [])
        self.assertIn("DES: 17", t20)                                         # Tormenta20's Portuguese attributes
        self.assertIn("Nível: 4", t20)
        self.assertNotIn("STR", statusbook.custom_fields(sheets.by_id("dnd5e")["text"]))

    def test_a_lone_attribute_like_label_stays_the_cards_own_field(self):
        tpl = "INFO\n- Body: [Grade] [[X]/100]\n- INT: [Grade] [[X]/100]"
        self.assertEqual(statusbook.custom_fields(tpl), ["Body", "INT"])      # Lumencia's INT is a grade, not the stat

    def test_card_info_block_wins_over_a_picked_sheet(self):
        own = {"information": {"post_history": "Rules.\n\nINFO\nTier: [Tier]"}, "sheet_template": "HP: [HP]"}
        self.assertIn("Tier", statusbook.template_of(own))
        self.assertEqual(statusbook.template_of({"sheet_template": "Mood: [Mood]"}), "Mood: [Mood]")
        self.assertIsNone(statusbook.template_of({"sheet_template": "no placeholders"}))
        self.assertIn("status", resolve_features({"mode": "character", "sheet_template": "Mood: [Mood]"})["panels"])


class GameSheetTests(unittest.TestCase):
    def test_a_game_picks_its_sheet_without_changing_the_card(self):
        svc = make_services()
        sc = svc.scenarios.create({"name": "Plain", "mode": "gm_world", "opening_message": "Hello."})
        conv = svc.conversations.create(svc.scenarios.get(sc["id"]))
        svc.conversations.set_sheet_template(conv["id"], sheets.by_id("cthulhu7")["text"])
        snap = svc.conversations.get(conv["id"])["scenario"]
        self.assertIn("Sanity", statusbook.custom_fields(statusbook.template_of(snap)))
        self.assertFalse(svc.scenarios.get(sc["id"])["data"].get("sheet_template"))
        self.assertEqual(svc.scenarios.create({"name": "S", "sheet_template": "HP: [HP]"})["data"]["sheet_template"], "HP: [HP]")


if __name__ == "__main__":
    unittest.main()


BOOK = """Part 1: The Old Road

The Toll Bridge
p5
Read the following boxed text when the heroes arrive:

Rain drums on your hood as you reach a narrow stone bridge. A rusted chain blocks the way, and a hut leans beside it.

Three bandits are hiding in the hut. They demand ten silver pieces from anyone who wants to cross.
A character who succeeds on a DC 13 Wisdom (Insight) check sees that the bandits are bluffing about the crossbows.

Developments
If the heroes pay, the bandits let them pass. Award each character 50 XP for getting across.

Mill Ruins
The road ends at a ruined mill. The keyed areas follow.

1. Yard
Weeds choke the yard. You hear the creak of the broken wheel turning in the wind.

A character who searches finds tracks leading to area 2. A DC 12 Dexterity saving throw avoids the loose boards.

2. Cellar
Stairs lead down from the yard.

The cellar is cold and smells of old flour, damp stone and something much worse beneath the floor.

Grak the bugbear sleeps here with his pet wolf, Fang.

Treasure
A locked chest holds 40 gold pieces.

Roleplaying Mara
Mara is the miller's daughter, held by the bandits. She knows the bugbear's name.
"""


class WikiResearchTests(unittest.IsolatedAsyncioTestCase):
    async def test_find_list_read_and_build_a_card(self):
        from app import wikiresearch as W
        pages = {
            "Hero Saga": "'''Hero Saga''' is a series about a [[academy|magic academy]].\n== Plot ==\nStuff.",
            "Aya Kurogane": "{{Infobox|age=16}}\n'''Aya Kurogane''' is the [[protagonist]]. She wields a cursed blade.\n"
                            "== Appearance ==\nShort black hair.\n== Personality ==\nStubborn and kind.",
            "Sun Academy": "The '''Sun Academy''' is the school where sorcerers train.<ref>x</ref>",
        }
        calls = []

        async def fetch(url):
            calls.append(url)
            if "meta=siteinfo" in url:
                if "hero-saga.fandom" not in url:
                    raise OSError("no wiki")
                return {"query": {"general": {"sitename": "Hero Saga Wiki", "mainpage": "Hero Saga Wiki"}}}
            if "list=search" in url:
                return {"query": {"search": [{"title": "Hero Saga"}]}}
            if "list=categorymembers" in url:
                if "Characters" in url and "Main" not in url and "Female" not in url and "Male" not in url:
                    return {"query": {"categorymembers": [{"title": "Aya Kurogane"}, {"title": "List of characters"}]}}
                if "Locations" in url:
                    return {"query": {"categorymembers": [{"title": "Sun Academy"}]}}
                return {"query": {"categorymembers": []}}
            if "prop=info" in url:
                return {"query": {"pages": {"1": {"title": "Aya Kurogane", "length": 9000}, "2": {"title": "Sun Academy", "length": 3000}}}}
            if "action=parse" in url:
                from urllib.parse import unquote
                title = unquote(url.split("page=")[1].split("&")[0])
                return {"parse": {"wikitext": {"*": pages[title]}}}
            raise AssertionError(url)

        W.GAP = 0
        wiki = await W.find_wiki(fetch, "Hero Saga")
        self.assertEqual(wiki["api"], "https://hero-saga.fandom.com/api.php")
        self.assertEqual(wiki["work"], "Hero Saga")
        listed = await W.list_pages(fetch, wiki["api"])
        self.assertEqual([p["title"] for p in listed["characters"]], ["Aya Kurogane"])     # "List of..." skipped
        self.assertEqual([p["title"] for p in listed["lore"]], ["Sun Academy"])
        events = [e async for e in W.research(fetch, wiki["api"], wiki["sitename"], "Hero Saga", ["Aya Kurogane"], ["Sun Academy"])]
        card = events[-1]["card"]
        self.assertEqual(card["name"], "Hero Saga")
        self.assertIn("magic academy", card["world"])
        aya = card["npcs"][0]
        self.assertEqual(aya["name"], "Aya Kurogane")
        self.assertIn("cursed blade", aya["description"])
        self.assertEqual(aya["personality"], "Stubborn and kind.")
        self.assertNotIn("Infobox", aya["description"])
        names = [e["name"] for e in card["lorebook"]["entries"]]
        self.assertIn("Sun Academy", names)
        self.assertNotIn("<ref>", card["lorebook"]["entries"][0]["content"])
        self.assertIn("Aya Kurogane", events[-1]["notes"])
        from app.scenarios import normalize_scenario
        self.assertEqual(normalize_scenario(card)["npcs"][0]["name"], "Aya Kurogane")    # a valid card

    def test_nothing_found_explains_what_to_do(self):
        from app import wikiresearch as W
        with self.assertRaises(W.ResearchError):
            W.wiki_candidates("  ")


class ReputationTests(unittest.IsolatedAsyncioTestCase):
    def test_events_have_fixed_values_and_repeats_count_less(self):
        from app import reputation as R
        log = []
        self.assertEqual(R.delta_for("defended", "Lilia", log), 12)
        values = []
        for _ in range(4):
            d = R.delta_for("kind_words", "Lilia", log)
            values.append(d)
            R.remember({"rep_log": log}, "Lilia", "kind_words", d, "praised her")
        self.assertEqual(values, [4, 2, 1, 0])                              # compliments can't be farmed
        self.assertEqual(R.delta_for("kind_words", "Sera", log), 4)         # someone else: full value
        self.assertEqual(R.delta_for("nonsense", "Lilia", log), 0)
        self.assertEqual(R.level(-90)[0], "mortal enemy")
        self.assertEqual(R.level(55)[0], "close")
        self.assertIn("secrets", R.level(55)[1])
        self.assertIn("deeply bonded", R.scale_text())

    async def test_the_tracker_names_the_event_and_the_app_counts_it(self):
        from tests.test_core import FakeLLM, collect, new_game
        llm = FakeLLM()
        llm.analysis = {"relationship_changes": [{"npc": "Doran", "event": "defended", "reason": "stood up for Doran"}]}
        s = make_services(llm)
        cid = new_game(s, "gm_cast")
        events = await collect(s.engine.send(cid, "I stand between Doran and the thugs."))
        self.assertEqual(s.conversations.find_npc(cid, "Doran")["relationship"], 12)
        changes = " ".join(" ".join(e.get("changes") or []) for e in events if e["type"] == "state")
        self.assertIn("defended them", changes)
        await collect(s.engine.send(cid, "I stand up for Doran again."))
        self.assertEqual(s.conversations.find_npc(cid, "Doran")["relationship"], 18)   # 12 + 6 (a repeat)
        self.assertEqual(len(s.conversations.get_state(cid)["rep_log"]), 2)
        prompt = llm.stream_calls[-1][0]["content"]
        self.assertIn("Characters act by their level", prompt)


STATBLOCK = """# Appendix B: Monsters

# Cave Rat

___
>## Cave Rat
>*Small Beast, Unaligned*
>___
>- **Armor Class** 12 (natural armor)
>- **Hit Points** 9 (2d6 + 2)
>- **Speed** 30 ft.
>- **Initiative** +2 (12)
>___
>|STR|DEX|CON|INT|WIS|CHA|
>|:---:|:---:|:---:|:---:|:---:|:---:|
>|7 (-2)|15 (+2)|12 (+1)|2 (-4)|10 (+0)|4 (-3)|
>___
>- **Senses** Darkvision 30 ft., Passive Perception 10
>- **Challenge** 1/8 (XP 1.100; PB +2)
>___
>***Pack Tactics.*** The rat has advantage when an ally is near.
>
>### Actions
>***Bite.*** *Melee Weapon Attack:*  +4 to hit, reach 5 ft., one target. *Hit:* 4 (1d4 + 2) piercing damage.
"""

MDBOOK = """# Introduction

### Background
An old mine was lost.

# The Road

Read the boxed text when you're ready to start.

>>You walk the muddy road toward the hills.
>>
>>Crows watch you from the trees.
>>

### Rat Den

>>A low cave that smells of wet fur.
>>

Three cave rats are hiding here. Klarg will build a throne from your bones, says a goblin.

**Developments**

If the rats flee, award each character 25 XP.

#### 1. Burrow

>>A narrow burrow.
>>

#### Treasure

A copper ring.

# Appendix B: Monsters
"""




if __name__ == "__main__":
    unittest.main()
