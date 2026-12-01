"""The story keeps room in a small window, and what gets cut for it stays the same from turn to turn."""
import unittest

from app.prompts import HISTORY_FLOOR, PromptBuilder, fit_lore, reply_token_limit
from app.util import estimate_tokens
from tests.test_core import make_services

CTX = 8192
MESSAGE = "The road goes on and the two of them keep talking about it. " * 14  # ~250 tokens


def paragraphs(n_chars: int) -> str:
    one = "She keeps the old inn by the river and remembers every guest who ever slept there.\n\n"
    return one * (n_chars // len(one))


def history(n: int, text: str = MESSAGE) -> list[dict]:
    return [{"id": i + 1, "role": "user" if i % 2 == 0 else "assistant", "content": f"{i} {text}", "meta": {}}
            for i in range(n)]


class HistoryRoomTests(unittest.TestCase):
    def setUp(self):
        s = make_services()
        sc = s.scenarios.get(next(x["id"] for x in s.scenarios.list() if x["mode"] == "character"))
        conv = s.conversations.create(sc)
        self.scenario = conv["scenario"]
        self.state = s.conversations.get_state(conv["id"])
        self.npcs = s.conversations.list_npcs(conv["id"])
        self.settings = s.settings.all() | {"context_window": CTX, "max_tokens": 600}

    def build(self, description: str, n: int, examples: str = "", **kw):
        scenario = {**self.scenario, "information": {"description": description, "example_messages": examples}}
        args = dict(scenario=scenario, state=self.state, npcs=self.npcs, summary="", memories=[], skills=[],
                    history=history(n), settings=self.settings)
        args.update(kw)
        return PromptBuilder().build(**args)

    def tight_description(self) -> str:
        """The longest description that still needs no cut: the story's room is then just above its floor."""
        _, debug = self.build("", 21)
        spare = (CTX - debug["system_tokens"] - reply_token_limit(self.settings) - 150
                 - HISTORY_FLOOR - int(CTX * 0.15) - 120)
        return paragraphs(int((spare - 60) * 3.3))

    def test_recent_story_keeps_its_floor_on_every_turn(self):
        description = self.tight_description()
        one_message = len(MESSAGE) // 3 + 10
        for n in range(21, 45, 2):  # the newest message is the player's
            with self.subTest(messages=n):
                _, debug = self.build(description, n)
                self.assertEqual(debug["dropped_sections"], [])
                self.assertGreaterEqual(debug["history_tokens"], HISTORY_FLOOR - one_message)
                self.assertLessEqual(debug["prompt_tokens"] + reply_token_limit(self.settings), CTX)

    def test_floor_holds_when_the_turn_brings_a_lot_of_notes(self):
        description = self.tight_description()
        notes = [("Duels", "A duel is fought in turns and every blow is described in order. " * 40)]  # ~800 tokens: inside the 15% set aside for notes
        one_message = len(MESSAGE) // 3 + 10
        for n in range(21, 45, 2):
            with self.subTest(messages=n):
                _, debug = self.build(description, n, rules_now=notes)
                self.assertGreaterEqual(debug["history_tokens"], HISTORY_FLOOR - one_message)

    def test_examples_give_way_before_the_story(self):
        description = self.tight_description() + paragraphs(1600)  # ~480 tokens too many
        msgs, debug = self.build(description, 9, examples="A sample of how the scene should sound. " * 70)
        self.assertEqual(debug["dropped_sections"], ["card_examples dropped"])
        self.assertIn(description.strip(), msgs[0]["content"])
        self.assertGreaterEqual(debug["history_tokens"], HISTORY_FLOOR - len(MESSAGE) // 3 - 10)

    def test_the_description_is_never_cut_even_when_it_is_too_big(self):
        description = paragraphs(15000)
        with self.assertLogs("app.prompts", "WARNING") as logs:
            msgs, debug = self.build(description, 21)
        self.assertIn(description.strip(), msgs[0]["content"])
        self.assertEqual([d for d in debug["dropped_sections"] if "description" in d], [])
        self.assertIn("shorten the card", " ".join(logs.output))
        self.assertLessEqual(debug["prompt_tokens"] + reply_token_limit(self.settings), CTX)

    def test_cut_is_the_same_whatever_the_turn_brings(self):
        description = paragraphs(15000)
        examples = "A sample of how the scene should sound. " * 70
        first, d1 = self.build(description, 7, examples=examples)
        lore = {"name": "River", "keys": ["road"], "content": "The river floods every spring. " * 40}
        second, d2 = self.build(description, 9, examples=examples, lore=([], [lore]),
                                memories=[{"text": "A long remembered fact. " * 20, "message_id": None}])
        self.assertTrue(d1["dropped_sections"])
        self.assertEqual(d1["dropped_sections"], d2["dropped_sections"])
        self.assertEqual(first[0]["content"], second[0]["content"])

    def test_entries_that_came_up_together_all_arrive(self):
        # three profiles of ~200-300 tokens, as when one line names several people and a place
        entries = [{"name": name, "keys": [name], "content": f"{name}. " + "Known to everyone at the academy. " * 25}
                   for name in ("Celestials", "Prodigies", "Zemira")]
        msgs, _ = self.build(paragraphs(3000), 21, lore=([], entries))
        for e in entries:
            self.assertIn(e["content"].strip(), msgs[-1]["content"])

    def test_nothing_is_cut_when_there_is_room(self):
        description = paragraphs(3000)
        msgs, debug = self.build(description, 41)
        self.assertEqual(debug["dropped_sections"], [])
        self.assertIn(description.strip(), msgs[0]["content"])


class LoreRoomTests(unittest.TestCase):
    def test_an_oversize_first_entry_is_shortened_at_a_paragraph(self):
        entry = {"name": "Inn", "keys": ["inn"], "content": paragraphs(2400)}  # ~700 tokens
        original = entry["content"]
        kept = fit_lore([entry], 409)
        self.assertEqual(len(kept), 1)
        self.assertLessEqual(estimate_tokens(kept[0]["content"]), 409)
        self.assertTrue(original.startswith(kept[0]["content"]))
        self.assertTrue(kept[0]["content"].endswith("slept there."))
        self.assertEqual(entry["content"], original, "the card's own entry must not change")

    def test_an_entry_that_fits_is_left_whole(self):
        entry = {"name": "Inn", "keys": ["inn"], "content": paragraphs(600)}
        self.assertEqual(fit_lore([entry], 409), [entry])


if __name__ == "__main__":
    unittest.main()
