"""The prompts talk about roleplay: nothing of the removed tabletop mode (armour class, ability modifiers)."""
import copy
import unittest

from app.prompts import describe_player, describe_state
from app.scenarios import GENERATOR_PROMPT
from app.state import DEFAULT_STATE


class RoleplayPromptTests(unittest.TestCase):
    def test_state_has_hp_but_no_armour_class(self):
        text = describe_state(copy.deepcopy(DEFAULT_STATE))
        self.assertIn("HP 10/10", text)
        self.assertNotIn("AC ", text)

    def test_player_numbers_have_no_ability_modifiers(self):
        text = describe_player(copy.deepcopy(DEFAULT_STATE), numbers=True)
        self.assertIn("Stats: STR 10", text)
        for word in ("(+0)", "low STR", "wizard"):
            self.assertNotIn(word, text)

    def test_card_generator_asks_for_no_tabletop_numbers(self):
        for word in ('"ac"', '"STR"'):
            self.assertNotIn(word, GENERATOR_PROMPT)


if __name__ == "__main__":
    unittest.main()
