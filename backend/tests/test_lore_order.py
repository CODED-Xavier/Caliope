import unittest

from app.cardextras import _needs
from app.lorebook import select_entries


class NewestFirst(unittest.TestCase):
    BOOK = {"scan_depth": 4, "entries": [
        {"keys": ["harbour"], "priority": 90, "content": "Harbour rules. " * 30},
        {"keys": ["odile"], "priority": 40, "content": "Odile profile. " * 30},
        {"keys": ["bram"], "priority": 40, "insertion_order": 1, "content": "Bram profile. " * 30},
    ]}

    def chosen(self, *texts, budget=150):
        return [e["keys"][0] for e in select_entries(self.BOOK, list(texts), budget)[1]]

    def test_who_the_newest_message_names_gets_the_room(self):
        self.assertEqual(self.chosen("I talk to Odile.", "The harbour is loud. Bram waves."), ["odile"])

    def test_priority_still_rules_among_equals(self):
        self.assertEqual(self.chosen("Odile, is the harbour safe?"), ["harbour"])
        self.assertEqual(self.chosen("Odile and Bram argue.", budget=1000), ["odile", "bram"])

class EndingConditions(unittest.TestCase):
    def test_nine_conditions_survive(self):
        rules = [{"field": "Ship", "not": str(i)} for i in range(9)]
        self.assertEqual(len(_needs(rules)), 9)


if __name__ == "__main__":
    unittest.main()
