"""M9: what each turn sends follows who is here, and gives way before the recent story disappears."""
import unittest

from app import prompts
from app.state import new_state

from tests.test_core import make_services


def npc(name):
    return {"id": 1, "name": name, "active": True, "met": True, "in_prompt": False, "relationship": 0, "description": "",
            "personality": "", "speech_style": "", "notes": ""}


def entry(name, text):
    return {"name": name, "content": text, "keys": [name], "priority": 0}


def turn(i, role, text):
    return {"id": i, "role": role, "content": text, "meta": {}}


CAST = [npc("Vesna"), npc("Wren")]


def build(lore=(), present=None, history=None, window=8192, memories=(), hint="a red scarf", world=""):
    s = make_services()
    settings = {**s.settings.all(), "context_window": window}
    history = history or [turn(1, "user", "I look around.")]
    messages, debug = prompts.PromptBuilder().build(
        scenario={"name": "T", "mode": "gm_world", "world": world}, state=new_state({}, "Ilse"), npcs=CAST, summary="",
        memories=list(memories), skills=[], history=history, settings=settings, lore=([], list(lore)),
        appearance_hint=hint, present=present, player_name="Ilse")
    return "\n".join(m["content"] for m in messages), debug


class WhoIsHereDecides(unittest.TestCase):
    LORE = [entry("Vesna", "VESNA-LORE"), entry("Wren", "WREN-LORE"), entry("Library", "LIBRARY-LORE")]

    def test_lore_about_someone_absent_is_left_out(self):
        text, _ = build(self.LORE, present=[CAST[0]])
        self.assertIn("VESNA-LORE", text)
        self.assertIn("LIBRARY-LORE", text)
        self.assertNotIn("WREN-LORE", text)

    def test_naming_them_brings_their_lore_back(self):
        text, _ = build(self.LORE, present=[CAST[0]], history=[turn(1, "user", "Where is Wren?")])
        self.assertIn("WREN-LORE", text)

    def test_director_off_sends_everything(self):
        text, _ = build(self.LORE)
        self.assertIn("WREN-LORE", text)
        self.assertIn("a red scarf", text)

    def test_no_looks_for_a_newcomer_when_someone_is_here(self):
        self.assertNotIn("a red scarf", build(present=[CAST[0]])[0])
        self.assertIn("a red scarf", build(present=[])[0])


class TheStoryKeepsRoom(unittest.TestCase):
    LORE = [entry(f"Place {i}", f"LORE{i} " + "stone walls and old banners " * 12) for i in range(6)]
    MEMORIES = [{"id": i, "text": f"MEMORY{i} " + "something happened " * 6, "message_id": None} for i in range(8)]

    def story(self, rounds):
        out = []
        for i in range(rounds):
            out += [turn(2 * i + 1, "user", f"move {i} " + "and I go on " * 20),
                    turn(2 * i + 2, "assistant", f"reply {i} " + "the hall is loud " * 60)]
        return out + [turn(99, "user", "I wait.")]

    def test_extras_give_way_when_the_story_would_vanish(self):
        text, debug = build(self.LORE, history=self.story(6), window=4096, memories=self.MEMORIES,
                            world="The land is old and wide. " * 145)
        self.assertIn("LORE0", text)
        self.assertNotIn("LORE1", text)
        self.assertNotIn("MEMORY5", text)
        self.assertGreater(debug["history_messages"], 2)
        self.assertIn("older memories", debug["gave_way"])

    def test_nothing_is_dropped_when_there_is_room(self):
        text, debug = build(self.LORE, history=self.story(1), memories=self.MEMORIES)
        self.assertIn("LORE5", text)
        self.assertIn("MEMORY5", text)
        self.assertFalse(debug["gave_way"])


if __name__ == "__main__":
    unittest.main()
