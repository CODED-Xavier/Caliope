"""The engine reuses what it already read: the warm-up and the real turn share their beginning, and the story has a size."""
import os
import unittest

from app import statusbook
from app.prompts import ANALYSIS_SCHEMA, PromptBuilder, analysis_schema, history_target
from app.signals import unknown_names
from app.util import estimate_tokens
from tests.test_core import make_services
from tests.test_prompt_budget import CTX, history


class ReuseTests(unittest.TestCase):
    def setUp(self):
        s = make_services()
        sc = s.scenarios.get(next(x["id"] for x in s.scenarios.list() if x["mode"] == "gm_world"))
        conv = s.conversations.create(sc)
        self.args = dict(scenario=conv["scenario"], state=s.conversations.get_state(conv["id"]),
                         npcs=s.conversations.list_npcs(conv["id"]), summary="", skills=[],
                         settings=s.settings.all() | {"context_window": CTX, "max_tokens": 600})

    def build(self, last: str, memories=(), hint="", n=9):
        turns = history(n)
        turns[-1] = {**turns[-1], "content": last}
        lore = ([], [{"content": "The old bridge was built by giants. " * 20, "name": "Bridge", "keys": ["bridge"]}])
        return PromptBuilder().build(**self.args, history=turns, memories=list(memories), lore=lore, appearance_hint=hint)

    def test_the_warm_up_and_the_turn_differ_only_near_the_end(self):
        warm, _ = self.build("…")
        real, _ = self.build("I cross the bridge.", memories=[{"text": "Mira owes you a favour.", "message_id": None}],
                             hint="red hair")
        self.assertEqual(warm[:-1], real[:-1])
        same = os.path.commonprefix([warm[-1]["content"], real[-1]["content"]])
        self.assertIn("The old bridge was built by giants.", same)
        self.assertIn("## Current game state", same)

    def test_the_story_has_a_target_size_even_with_room_to_spare(self):
        _, debug = self.build("Go on.", n=81)
        self.assertLessEqual(debug["history_tokens"], history_target(CTX) + estimate_tokens(history(1)[0]["content"]))
        self.assertGreater(debug["trimmed_messages"], 0)


class TrackerTests(unittest.TestCase):
    def test_the_instructions_are_short_and_the_same_every_turn(self):
        s = make_services()
        sc = s.scenarios.get(next(x["id"] for x in s.scenarios.list() if x["mode"] == "gm_world"))
        conv = s.conversations.create(sc)
        npcs = s.conversations.list_npcs(conv["id"])
        state = s.conversations.get_state(conv["id"])
        args = dict(scenario=conv["scenario"], npcs=npcs, tracker="lite", calendar={"enabled": True})
        one = PromptBuilder().analysis_messages(state=state, exchanges=[("Hi", "Hello.")], status_fields="- status_changes: x", **args)
        two = PromptBuilder().analysis_messages(state={**state, "location": "Docks"}, exchanges=[("Bye", "Later.")], **args)
        self.assertEqual(one[0], two[0])
        self.assertLessEqual(estimate_tokens(one[0]["content"]), 400)
        self.assertNotIn("festival is on", one[0]["content"])  # an example the model used to copy as a real appointment

    def test_answers_are_capped_and_no_new_characters_without_a_new_name(self):
        schema = analysis_schema("lite", calendar=True, new_names=False)
        self.assertEqual(schema["properties"]["new_npcs"]["maxItems"], 0)
        self.assertEqual(schema["properties"]["memories"]["maxItems"], 2)
        self.assertEqual(schema["properties"]["memories"]["items"]["properties"]["text"]["maxLength"], 140)
        self.assertGreater(analysis_schema("lite")["properties"]["new_npcs"]["maxItems"], 0)
        self.assertNotIn("maxItems", ANALYSIS_SCHEMA["properties"]["memories"])  # the shared template is untouched

    def test_unknown_names(self):
        self.assertEqual(unknown_names("The guard turns to Doran. Mira nods.", ["Mira"]), ["Doran"])
        self.assertEqual(unknown_names("Hello. Good morning, Mira.", ["Mira"]), [])
        self.assertEqual(unknown_names("Corvin waves. Corvin laughs.", []), ["Corvin"])

    def test_a_change_is_not_written_as_the_value(self):
        state = {"card_status": {"Martial": "3"}}
        self.assertEqual(statusbook.apply_changes(state, "Martial: [1-10]", [{"field": "Martial", "value": "+1"}]), [])
        self.assertEqual(state["card_status"]["Martial"], "3")


if __name__ == "__main__":
    unittest.main()
