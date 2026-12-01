"""Fixed scenes: the branch is chosen by code from the sheet, and only the current short beat reaches the prompt."""
import unittest

from app import routes
from app.state import normalize_state
from app.util import estimate_tokens

SCENE = """Registration at the pavilion.
[if Affiliation, class: Magic]
Professor Hedda registers the player.
[else]
Professor Quennell registers the player.
[end]
[if any: Zemira | katana]
Professor Ozren drifts over.
[end]
[if not Affiliation: Magic]
No wands here.
[end]"""

PICK = """The courtyard.
[one of]
[if Affiliation: Magic] Tamsin offers supplies.
[if Affiliation: Knight] Nadia asks for a spar.
Odile walks past.
[end]
End on a choice."""


def state(**status):
    return {"player": {"name": "Ilse", "class": ""}, "card_status": status}


class BranchTests(unittest.TestCase):
    def test_only_the_matching_branch_stays(self):
        text = routes.branch(SCENE, state(Affiliation="Magic Department"))
        self.assertIn("Hedda", text)
        self.assertNotIn("Quennell", text)
        self.assertNotIn("Ozren", text)
        self.assertNotIn("No wands", text)
        self.assertNotIn("[", text)

    def test_else_and_any_field(self):
        st = state(Affiliation="Knight Department", Inventory="a katana")
        text = routes.branch(SCENE, st)
        self.assertIn("Quennell", text)
        self.assertIn("Ozren", text)
        self.assertIn("No wands", text)

    def test_one_of_picks_the_option_that_fits_the_sheet(self):
        self.assertIn("Tamsin", routes.branch(PICK, state(Affiliation="Magic Dept")))
        self.assertNotIn("Nadia", routes.branch(PICK, state(Affiliation="Magic Dept")))
        other = routes.branch(PICK, state(Affiliation="Theology"))
        self.assertIn("Odile", other)
        self.assertNotIn("Tamsin", other)
        self.assertIn("End on a choice.", other)

    def test_one_of_is_the_same_every_turn(self):
        text = "[one of]\nAna waves.\nBea waves.\nCia waves.\n[end]"
        self.assertEqual(len({routes.branch(text, state()) for _ in range(20)}), 1)

    def test_text_without_markers_is_unchanged(self):
        self.assertEqual(routes.branch("A [fight] is coming.", state()), "A [fight] is coming.")


class BeatTests(unittest.TestCase):
    def test_a_long_scene_is_cut_into_short_beats_without_losing_words(self):
        scene = " ".join(f"Sentence number {i} describes the hall in some detail." for i in range(40))
        beats = routes.beats(scene)
        self.assertGreater(len(beats), 1)
        self.assertTrue(all(estimate_tokens(b) <= routes.BEAT_TOKENS for b in beats))
        self.assertEqual(" ".join(beats).split(), scene.split())

    def test_dashes_force_a_beat(self):
        self.assertEqual(routes.beats("One.\n---\nTwo."), ["One.", "Two."])

    def test_only_the_current_beat_is_planned_and_replies_move_on(self):
        route = {"scenes": ["Bell rings.\n---\nYou sit.", "The speech."]}
        st = {"player": {}, "script": {"next": 0}}
        self.assertIn("Bell rings.", routes.planned_scene(route, st))
        self.assertNotIn("You sit.", routes.planned_scene(route, st))
        self.assertTrue(routes.advance(st, route))
        self.assertIn("You sit.", routes.planned_scene(route, st))
        routes.advance(st, route)
        self.assertIn("The speech.", routes.planned_scene(route, st))
        routes.advance(st, route)
        self.assertEqual(routes.planned_scene(route, st), "")
        self.assertFalse(routes.advance(st, route))

    def test_a_scene_with_nothing_for_this_sheet_is_skipped(self):
        route = {"scenes": ["[if Affiliation: Magic]\nMagic only.\n[end]", "Everyone."]}
        st = {"player": {}, "script": {"next": 0}}
        self.assertIn("Everyone.", routes.planned_scene(route, st))
        routes.advance(st, route)
        self.assertEqual(routes.planned_scene(route, st), "")

    def test_the_beat_survives_saving(self):
        self.assertEqual(normalize_state({"script": {"next": 1, "beat": 2}})["script"], {"next": 1, "beat": 2})

    def test_sentences_already_in_the_description_leave_the_scene(self):
        known = "Professor Ozren fans herself on the stage and looks half asleep all morning."
        route = {"scenes": [f"The hall fills up. {known}"]}
        plan = routes.planned_scene(route, {"player": {}}, f"Cast notes. {known}")
        self.assertIn("The hall fills up.", plan)
        self.assertNotIn("fans herself", plan)


if __name__ == "__main__":
    unittest.main()
