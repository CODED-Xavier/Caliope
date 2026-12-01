"""M7 stage 1: who is in the scene is kept by code (app/scene.py), never decided by the model."""
import unittest

from app import scene
from app.util import estimate_tokens

from tests.test_core import collect, make_services

CAST = ["Vesna Vale", "Captain Doran Hale", "Wren"]
PLACES = [{"name": "Library", "aliases": ["biblioteca"]}, {"name": "Great Hall", "aliases": []}]


def player(text, here=(), out=(), moved=None, skipped=False):
    sc = {"here": list(here), "out": list(out)}
    return scene.apply_player(sc, text, CAST, PLACES, moved=moved, skipped=skipped)


class PlayerEnters(unittest.TestCase):
    def test_talking_to_someone_brings_them_in(self):
        for text in ['"Vesna, are you there?"', '"Good morning, Vesna."', "I greet Vesna.", "I ask Vesna about the key.",
                     "Falo com a Vesna sobre o mapa.", "Pergunto à Vesna se ela viu a chave.", '"Vesna!"',
                     "Hi Vesna, long time.", "Vesna, come here.", "Me aproximo da Vesna."]:
            self.assertEqual(player(text)["here"], ["Vesna Vale"], text)

    def test_only_mentioning_does_not(self):
        for text in ["I think about Vesna.", "Where is Vesna?", '"Have you seen Vesna?"', "'Vesna, I miss you'",
                     "I ask Wren about Vesna.", "Penso na Vesna.", '"Onde está a Vesna?"', "/is Vesna here?",
                     "I want to talk to Vesna.", "Pergunto pela Vesna."]:
            self.assertNotIn("Vesna Vale", player(text)["here"], text)

    def test_negated_sentences_do_not_count(self):
        for text in ["I don't talk to Vesna.", "I never greet Vesna.", "Não falo com a Vesna."]:
            self.assertEqual(player(text)["here"], [], text)

    def test_who_you_called_answers(self):
        sc = player('"Wren, what happened?"', here=["Vesna Vale", "Wren"])
        self.assertEqual(sc["called"], ["Wren"])
        self.assertEqual(scene.answers(sc), "Wren")

    def test_someone_you_removed_stays_out(self):
        self.assertEqual(player('"Vesna, wait!"', out=["Vesna Vale"])["here"], [])


class ReplyEnters(unittest.TestCase):
    def reply(self, text, here=(), user="I look around.", out=()):
        return scene.apply_reply({"here": list(here), "out": list(out)}, user, text, CAST)

    def test_acting_or_speaking_brings_them_in(self):
        for text in ["Vesna smiles at you.", "Vesna: \"Hello.\"", "**Vesna:** Hello.", "\"Hello,\" says Vesna.",
                     "Vesna sorri para você.", "\"Olá\", diz Vesna.", "Then Vesna slowly turns around.",
                     "[[show: Vesna Vale | happy]]\nA voice greets you.", "Vesna se aproxima da mesa."]:
            self.assertEqual(self.reply(text)["here"], ["Vesna Vale"], text)

    def test_only_citing_does_not(self):
        for text in ["You remember how Vesna smiled.", "\"Vesna smiles a lot,\" says the barkeep.",
                     "A portrait of Vesna hangs there.", "You wonder where Vesna sits now.",
                     "Vesna does not come.", "Você pensa se Vesna sorri assim."]:
            self.assertEqual(self.reply(text)["here"], [], text)

    def test_leaving_takes_them_out(self):
        for text in ["Vesna leaves.", "Vesna walks away.", "Vesna says goodbye.", "Vesna stands up and leaves the room.",
                     "Vesna sai da sala.", "Vesna vai embora.", "Vesna se despede e se afasta."]:
            self.assertEqual(self.reply(text, here=["Vesna Vale", "Wren"])["here"], ["Wren"], text)

    def test_leaving_something_is_not_leaving(self):
        for text in ["Vesna leaves the book on the table.", "Vesna does not leave.", "Vesna goes out of her way to help.", "\"Wren leaves,\" you hear."]:
            self.assertIn("Vesna Vale", self.reply(text, here=["Vesna Vale"])["here"], text)

    def test_your_farewell_takes_them_out_after_the_reply(self):
        for text in ['"Bye, Vesna."', "I say goodbye to Vesna.", "Me despeço da Vesna.", '"Tchau, Vesna!"']:
            self.assertEqual(player(text, here=["Vesna Vale"])["here"], ["Vesna Vale"], "she still hears it: " + text)
            self.assertEqual(self.reply("Vesna waves.", here=["Vesna Vale"], user=text)["here"], [], text)

    def test_removed_by_you_is_not_brought_back_by_the_story(self):
        self.assertEqual(self.reply("Vesna smiles.", out=["Vesna Vale"])["here"], [])

    def test_the_last_speaker_answers_when_nobody_was_called(self):
        sc = self.reply('Vesna: "One."\n\nWren: "Two."')
        self.assertEqual(sc["here"], ["Wren", "Vesna Vale"])
        self.assertEqual(scene.answers(sc), "Wren")


class MovingAndTime(unittest.TestCase):
    def test_a_new_place_empties_the_scene(self):
        sc = player("I walk to the Library.", here=["Vesna Vale", "Wren"], out=["Captain Doran Hale"], moved="Library")
        self.assertEqual((sc["here"], sc["out"]), ([], []))

    def test_you_take_someone_along(self):
        for text in ["I go to the Library with Vesna.", "Vou à biblioteca com a Vesna.", "Vesna and I walk to the Library.",
                     "I take Vesna and walk to the Library."]:
            self.assertEqual(player(text, here=["Vesna Vale", "Wren"], moved="Library")["here"], ["Vesna Vale"], text)

    def test_a_farewell_before_moving_does_not_bring_them(self):
        sc = player('"Bye, Vesna." I walk to the Library.', here=["Vesna Vale"], moved="Library")
        self.assertEqual(sc["here"], [])

    def test_a_time_skip_empties_the_scene(self):
        sc = player("", here=["Vesna Vale"], out=["Wren"], skipped=True)
        self.assertEqual((sc["here"], sc["out"]), ([], []))


class Corrections(unittest.TestCase):
    def test_add_and_remove(self):
        sc = scene.edit({"here": ["Wren"], "out": []}, remove="Wren")
        self.assertEqual((sc["here"], sc["out"]), ([], ["Wren"]))
        sc = scene.edit(sc, add="Wren")
        self.assertEqual((sc["here"], sc["out"], sc["fixed"]), (["Wren"], [], {"Wren": True}))


def npc(name, relationship=0, in_prompt=True, **extra):
    return {"name": name, "relationship": relationship, "in_prompt": in_prompt, "active": True, "description": "",
            "personality": "", "speech_style": "", **extra}


class Block(unittest.TestCase):
    def test_attitude_last_event_and_profile_only_when_unknown_to_the_model(self):
        people = [npc("Vesna", 24, in_prompt=False, description="A quiet archivist.", speech_style="soft"),
                  npc("Wren", description="Already in the card.")]
        text = scene.block(people, [{"npc": "Vesna", "event": "defended"}], [])
        self.assertIn("- Vesna (answers now): friendly, +24:", text)
        self.assertIn("Last between you: defended them.", text)
        self.assertIn("A quiet archivist.", text)
        self.assertIn("- Wren: neutral, +0:", text)
        self.assertNotIn("Already in the card.", text)
        self.assertIn("Do not bring in other named characters", text)
        lore = [{"name": "Vesna", "keys": [], "content": "x"}]
        self.assertNotIn("A quiet archivist.", scene.block(people, [], lore))

    def test_three_in_detail_and_a_ceiling(self):
        people = [npc(n, in_prompt=False, description="long words " * 80) for n in "Ana Bia Cida Dora Eva".split()]
        text = scene.block(people, [], [])
        self.assertIn("- Also here: Dora, Eva", text)
        self.assertLessEqual(estimate_tokens(text), scene.BLOCK_TOKENS)

    def test_nobody_here_sends_nothing(self):
        self.assertEqual(scene.block([], [], []), "")


class InTheGame(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.s = make_services()
        self.llm = self.s.llm if hasattr(self.s, "llm") else self.s.engine.llm
        self.llm.reply = "The room is quiet."

    def game(self, opening="Vesna smiles as you come in.", npcs=None, places=True, **extra):
        data = {"name": "Scene test", "mode": "gm_world", "opening_message": opening,
                "features": {"tracker": "off"},
                "places": [{"name": "Hall"}, {"name": "Library"}] if places else [],
                "npcs": npcs if npcs is not None else [
                    {"name": "Vesna", "relationship": 24, "in_prompt": False, "description": "A quiet archivist."},
                    {"name": "Wren"}, {"name": "Doran"}], **extra}
        return self.s.conversations.create(self.s.scenarios.create(data))["id"]

    def here(self, cid):
        return self.s.conversations.get_state(cid).get("present", {}).get("here")

    def prompt(self):
        return "\n".join(m["content"] for m in self.llm.stream_calls[-1])

    async def say(self, cid, text):
        events = await collect(self.s.engine.send(cid, text))
        self.assertFalse([e for e in events if e["type"] == "error"], events)
        return events

    async def test_the_opening_counts_and_the_block_replaces_relationships(self):
        cid = self.game()
        self.assertEqual(self.s.engine.scene_view(cid), {"here": ["Vesna"]})
        await self.say(cid, "I look around.")
        text = self.prompt()
        self.assertIn("## In the scene (decided by the app)", text)
        self.assertIn("A quiet archivist.", text)
        self.assertNotIn("## Relationships with the player", text)
        self.assertEqual(self.here(cid), ["Vesna"])

    async def test_switched_off_the_prompt_is_todays(self):
        self.s.settings.update({"scene_director": False})
        cid = self.game()
        await self.say(cid, '"Wren, hello."')
        text = self.prompt()
        self.assertIn("## Relationships with the player", text)
        self.assertNotIn("## In the scene", text)
        self.assertIsNone(self.here(cid))
        self.assertIsNone(self.s.engine.scene_view(cid))

    async def test_off_for_a_card_with_a_single_character(self):
        cid = self.game(npcs=[{"name": "Vesna"}])
        await self.say(cid, "I look around.")
        self.assertNotIn("## In the scene", self.prompt())
        self.assertIsNone(self.s.engine.scene_view(cid))

    async def test_your_words_count_before_the_prompt_and_the_reply_after(self):
        cid = self.game()
        self.llm.reply = 'Doran: "Who goes there?"'
        await self.say(cid, '"Wren, hello."')
        self.assertIn("- Wren (answers now)", self.prompt())
        self.assertEqual(self.here(cid), ["Doran", "Wren", "Vesna"])

    async def test_moving_applies_before_the_prompt(self):
        cid = self.game()
        events = await self.say(cid, "I walk to the Library.")
        self.assertIn("Current location: Library", self.prompt())
        self.assertNotIn("## In the scene", self.prompt())
        self.assertEqual(self.here(cid), [])
        chips = [c for m in self.s.conversations.list_messages(cid) for c in m["meta"].get("changes", [])]
        self.assertEqual(chips.count("Location: Library"), 1, events)

    async def test_a_card_without_places_keeps_people_when_you_move(self):
        cid = self.game(places=False)
        await self.say(cid, "I walk to the Library.")
        self.assertEqual(self.here(cid), ["Vesna"])

    async def test_a_time_skip_empties_the_scene(self):
        cal = {"enabled": True, "months": [{"name": "First", "days": 30}], "weekdays": ["One", "Two"]}
        cid = self.game(calendar=cal)
        await self.say(cid, "/wait 3 days")
        self.assertEqual(self.here(cid), [])

    async def test_undo_and_rewind_restore_the_list(self):
        cid = self.game()
        self.llm.reply = "Doran nods."
        await self.say(cid, '"Wren, hello."')
        self.s.engine.undo(cid)
        self.assertEqual(self.s.engine.scene_view(cid), {"here": ["Vesna"]})
        await self.say(cid, "I walk to the Library.")
        self.s.engine.rewind(cid, self.s.conversations.list_messages(cid)[0]["id"])
        self.assertEqual(self.s.engine.scene_view(cid), {"here": ["Vesna"]})
        self.assertNotEqual(self.s.conversations.get_state(cid).get("location"), "Library")

    async def test_resend_applies_the_new_words_over_the_old_list(self):
        cid = self.game()
        await self.say(cid, '"Wren, hello."')
        mine = [m for m in self.s.conversations.list_messages(cid) if m["role"] == "user"][-1]["id"]
        await collect(self.s.engine.resend(cid, mine, '"Doran, hello."'))
        self.assertEqual(self.here(cid), ["Doran", "Vesna"])
        await collect(self.s.engine.resend(cid, mine, "I wait."))
        self.assertEqual(self.here(cid), ["Vesna"])

    async def test_regenerate_keeps_your_correction(self):
        cid = self.game()
        await self.say(cid, "I look around.")
        self.s.engine.edit_scene(cid, remove="Vesna")
        self.s.engine.edit_scene(cid, add="Doran")
        self.llm.reply = "Vesna smiles."
        await collect(self.s.engine.regenerate(cid))
        self.assertEqual(self.here(cid), ["Doran"])
        self.assertNotIn("- Vesna", self.prompt())

    async def test_corrections_and_hidden_people(self):
        cid = self.game()
        self.s.engine.edit_scene(cid, add="Wren")
        self.assertEqual(self.here(cid), ["Wren", "Vesna"])
        wren = next(n for n in self.s.conversations.list_npcs(cid) if n["name"] == "Wren")
        self.s.conversations.update_npc(wren["id"], active=False)
        self.assertEqual(self.s.engine.scene_view(cid), {"here": ["Vesna"]})
        with self.assertRaises(ValueError):
            self.s.engine.edit_scene(cid, add="Wren")
        await self.say(cid, '"Wren, come."')
        self.assertNotIn("- Wren", self.prompt())

    async def test_a_roll_can_still_be_sent_again(self):
        cid = self.game()
        await self.say(cid, "/roll 1d20")
        mine = [m for m in self.s.conversations.list_messages(cid) if m["role"] == "user"][-1]
        events = await collect(self.s.engine.resend(cid, mine["id"], mine["content"]))
        self.assertFalse([e for e in events if e["type"] == "error"], events)

    async def test_resend_and_regenerate_after_moving(self):
        cid = self.game()
        await self.say(cid, "I walk to the Library.")
        await collect(self.s.engine.regenerate(cid))
        chips = [c for m in self.s.conversations.list_messages(cid) for c in m["meta"].get("changes", [])]
        self.assertEqual(chips.count("Location: Library"), 1)
        mine = [m for m in self.s.conversations.list_messages(cid) if m["role"] == "user"][-1]["id"]
        await collect(self.s.engine.resend(cid, mine, "I stay here."))
        self.assertNotEqual(self.s.conversations.get_state(cid).get("location"), "Library")
        self.assertEqual(self.here(cid), ["Vesna"])

    async def test_a_message_to_the_aedo_changes_nothing(self):
        cid = self.game()
        await self.say(cid, "/is Wren here?")
        self.assertIsNone(self.here(cid))

    async def test_editing_the_sheet_keeps_the_list(self):
        from app.state import normalize_state
        cid = self.game()
        await self.say(cid, '"Wren, hello."')
        kept = normalize_state(self.s.conversations.get_state(cid))
        self.assertEqual(kept["present"]["here"], ["Wren", "Vesna"])


if __name__ == "__main__":
    unittest.main()
