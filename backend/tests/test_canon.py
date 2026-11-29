"""Canon check: every fact the owner listed must still reach the prompt, as fixed text or as lore the question woke.

The facts are data (card/canon.json): {"card": name, "facts": [{"n", "ask", "expect": [snippets of the card]}]}.
The owner's card is read from the app's database (read-only) and played in an in-memory app; those tests are
skipped on a machine without the card or the facts file.
"""
import json
import sqlite3
import unittest
from pathlib import Path

from app import compiler
from app.scenarios import normalize_scenario
from tests.test_core import make_services

ROOT = Path(__file__).resolve().parents[2]
FACTS = ROOT / "card" / "canon.json"
DATABASE = ROOT / "backend" / "data" / "rpg.db"
NEEDED = 0.9  # card/TESTE-CANON.md: at least 9 of 10


def _flat(text: str) -> str:
    return " ".join((text or "").split()).lower()


async def unreachable(card: dict, facts: list[dict]) -> dict:
    """{fact number: the snippets its question did not bring into the prompt}."""
    s = make_services()
    s.settings.update({"context_window": 8192})  # the owner's window: it sets the lore budget
    # no opening and no route: only the card itself may answer, not a message already in the story
    data = {**card, "opening_message": "", "alternate_openings": [], "starts": [], "default_start": ""}
    conv_id = s.conversations.create(s.scenarios.create(data))["id"]
    lost = {}
    for fact in facts:
        messages = await s.engine._story_prompt(conv_id, s.settings.all(), extra_user=fact["ask"])
        # the question's own words must not count as the card's answer
        prompt = _flat("\n".join(m["content"] for m in messages).replace(fact["ask"], " "))
        missing = [x for x in fact["expect"] if _flat(x) not in prompt]
        if missing:
            lost[fact["n"]] = missing
    return lost


def owners_card(name: str) -> dict | None:
    if not DATABASE.exists():
        return None
    db = sqlite3.connect(DATABASE.as_uri() + "?mode=ro", uri=True)
    try:
        for (text,) in db.execute("SELECT data FROM scenarios ORDER BY id"):
            data = json.loads(text)
            if data.get("name") == name:
                return data
        return None
    finally:
        db.close()


class CheckTests(unittest.IsolatedAsyncioTestCase):
    async def test_fixed_text_and_woken_lore_count_but_sleeping_lore_and_the_question_do_not(self):
        card = normalize_scenario({
            "name": "Harbour", "information": {"description": "The harbour is called Port Salt."},
            "lorebook": {"entries": [{"name": "Mirela", "keys": ["Mirela"], "content": "Mirela keeps the lighthouse."},
                                     {"name": "Oskar", "keys": ["Oskar"], "content": "Oskar limps."}]}})
        facts = [{"n": 1, "ask": "Where are we?", "expect": ["called Port Salt"]},
                 {"n": 2, "ask": "Who is Mirela?", "expect": ["keeps the lighthouse"]},
                 {"n": 3, "ask": "Who is lame?", "expect": ["Oskar limps"]},
                 {"n": 4, "ask": "Is there a green flag?", "expect": ["green flag"]}]
        self.assertEqual(await unreachable(card, facts), {3: ["Oskar limps"], 4: ["green flag"]})


class OwnersCardTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        if not FACTS.exists():
            self.skipTest("no card/canon.json on this machine")
        listed = json.loads(FACTS.read_text(encoding="utf-8"))
        self.facts = listed["facts"]
        self.card = owners_card(listed["card"])
        if not self.card:
            self.skipTest("the card of card/canon.json is not saved on this machine")

    async def check(self, card: dict):
        lost = await unreachable(card, self.facts)
        self.assertGreaterEqual(len(self.facts) - len(lost), len(self.facts) * NEEDED,
                                f"facts that no longer reach the prompt: {lost}")

    async def test_the_original_description(self):
        await self.check({k: v for k, v in self.card.items() if k != "compiled"})

    async def test_the_compiled_card(self):
        # only what the games really use: a saved version, switched on, still matching the description
        if compiler.applied(self.card) is self.card:
            self.skipTest("no compiled version of this card is in use")
        await self.check(self.card)


if __name__ == "__main__":
    unittest.main()
