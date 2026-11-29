"""Every check shows its DC before the roll."""
import unittest

from app.checks import find_checks


class CheckDcTests(unittest.TestCase):
    def test_dc_shown_before_the_roll(self):
        self.assertEqual(find_checks("Make an DEX (Reaction) check to dodge the incoming arrows. DC 15.")[0]["dc"], 15)
        c = find_checks("Make an INT (Perception) check to assess the situation. DC 10.")[0]
        self.assertEqual((c["ability"], c["skill"], c["dc"]), ("WIS", "Perception", 10))  # Perception is WIS
        d = find_checks("Roll a CON saving throw.")[0]
        self.assertEqual((d["dc"], d.get("dc_default")), (12, True))
        self.assertEqual(find_checks("Make a hard STR (Athletics) check.")[0]["dc"], 20)
        self.assertEqual(len(find_checks("Make a STR check, DC 10. Then a DEX check, DC 12.")), 1)


if __name__ == "__main__":
    unittest.main()
