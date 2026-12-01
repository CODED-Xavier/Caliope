import unittest

from app import compiler
from app.lorebook import entry_triggered, select_entries
from app.scenarios import normalize_scenario
from tests.test_core import FakeLLM, collect, make_services, new_game

LINES = ("[Role: Narrator of a quiet harbour town. Never decide what the player does.]\n"
         "[Harbour: The old lighthouse of Port Salt is kept by Mirela Dunn, who owes money to the Tide Guild.]\n"
         "[Guild: Members of the Tide Guild wear green. Their leader is Oskar.]")

HEADINGS = ("# Premise\nA town by the sea.\n\nIt rains often.\n\n"
            "## Characters\n- Mirela Dunn: keeper of the light.\n- Dara: sells maps near the arena.\n")


def filler(n: int) -> str:
    return "\n".join(f"[Place {i}: The quarter of Vantor{chr(97 + i)} has a market. " + "Merchants shout all day. " * 20 + "]"
                     for i in range(n))


class SplitTests(unittest.TestCase):
    def test_every_line_of_the_card_is_in_a_block_word_for_word(self):
        for text in (LINES, HEADINGS, filler(12)):
            blocks = compiler.split_blocks(text)
            self.assertEqual(" ".join(" ".join(blocks).split()), " ".join(text.split()))

    def test_flush_lines_headings_and_named_bullets(self):
        self.assertEqual(len(compiler.split_blocks(LINES)), 3)
        blocks = compiler.split_blocks(HEADINGS)
        self.assertEqual(len(blocks), 3)  # the premise section, then one block per character
        self.assertIn("It rains often.", blocks[0])
        self.assertIn("## Characters", blocks[1])
        self.assertTrue(blocks[2].startswith("- Dara"))

    def test_a_huge_paragraph_is_cut_at_sentence_ends(self):
        text = "The bell rings over the water. " * 300
        blocks = compiler.split_blocks(text)
        self.assertGreater(len(blocks), 1)
        self.assertTrue(all(len(b) <= compiler.BLOCK_CHARS and b.endswith(".") for b in blocks))


class DraftTests(unittest.TestCase):
    def test_names_become_keywords_and_short_ones_match_whole_words(self):
        made = compiler.draft(HEADINGS)
        mirela, dara = made["blocks"][1], made["blocks"][2]
        self.assertIn("Mirela Dunn", mirela["keys"])
        entry = {"keys": dara["keys"], "enabled": True}
        self.assertTrue(entry_triggered(entry, "I look for Dara."))
        self.assertFalse(entry_triggered({"keys": [k for k in dara["keys"] if "Dara" in k]}, "We meet at the arena."))

    def test_the_description_stays_under_the_limit_and_rules_stay_in_it(self):
        made = compiler.draft(filler(15) + "\n[Rules: nobody dies without the player's consent.]")
        report = compiler.report(filler(15) + "\n[Rules: nobody dies without the player's consent.]", made)
        self.assertLessEqual(report["description_tokens"], compiler.DESCRIPTION_LIMIT)
        self.assertTrue(made["blocks"][-1]["keep"])
        self.assertGreater(report["entries"], 0)
        self.assertEqual(report["missing"], [])
        self.assertFalse(report["stale"])


class ReportTests(unittest.TestCase):
    def test_lost_text_missing_keywords_and_a_changed_card_are_reported(self):
        made = compiler.draft(LINES)
        for b in made["blocks"]:
            b["keep"] = False
        made["blocks"][2]["keys"] = []
        report = compiler.report(LINES, made)
        self.assertIn("Guild", report["no_keys"])
        self.assertTrue(any("Oskar" in m for m in report["missing"]))
        self.assertTrue(compiler.report(LINES + "\n[New: a storm.]", made)["stale"])

    def test_own_description_replaces_the_ticked_blocks_and_says_what_it_left_out(self):
        made = compiler.draft(LINES)
        made["override"] = "A harbour town."
        self.assertEqual(compiler.description_of(made), "A harbour town.")
        self.assertTrue(compiler.report(LINES, made)["missing"])


class StorageTests(unittest.TestCase):
    def test_saved_next_to_the_card_without_touching_the_description(self):
        made = compiler.draft(LINES)
        data = normalize_scenario({"name": "Harbour", "information": {"description": LINES}, "compiled": made})
        self.assertEqual(data["information"]["description"], LINES)
        self.assertEqual(data["compiled"], {**made, "use": True})
        self.assertNotIn("compiled", normalize_scenario({"name": "Plain"}))
        self.assertNotIn("compiled", normalize_scenario({"name": "Plain", "compiled": {"blocks": []}}))


def card(**extra) -> dict:
    made = compiler.draft(LINES)
    for i, b in enumerate(made["blocks"]):
        b["keep"] = i == 0
    return normalize_scenario({"name": "Harbour", "information": {"description": LINES}, "compiled": made, **extra})


class AppliedTests(unittest.TestCase):
    def test_the_short_description_goes_in_and_the_rest_waits_as_lore(self):
        data = card()
        out = compiler.applied(data)
        self.assertEqual(out["information"]["description"], LINES.split("\n")[0])
        self.assertEqual([e["content"] for e in out["lorebook"]["entries"]], LINES.split("\n")[1:])
        self.assertEqual(data["information"]["description"], LINES)  # the saved card is untouched
        self.assertEqual(data["lorebook"]["entries"], [])

    def test_the_cards_own_lore_comes_before_compiled_blocks(self):
        data = card(lorebook={"entries": [{"name": "Own", "keys": ["Oskar"], "content": "Oskar limps."}]})
        _, hit = select_entries(compiler.applied(data)["lorebook"], ["Where is Oskar?"], 800)
        self.assertEqual(hit[0]["name"], "Own")
        self.assertGreater(len(hit), 1)

    def test_the_original_is_used_when_switched_off_out_of_date_or_empty(self):
        off, stale, empty = card(), card(), card()
        off["compiled"]["use"] = False
        stale["information"]["description"] = LINES + "\n[New: a storm.]"
        for b in empty["compiled"]["blocks"]:
            b["keep"] = False
        for data in (off, stale, empty, normalize_scenario({"name": "Plain"})):
            self.assertIs(compiler.applied(data), data)

    def test_the_switch_is_saved_with_the_card_and_is_on_by_default(self):
        data = card()
        self.assertTrue(data["compiled"]["use"])
        data["compiled"]["use"] = False
        self.assertFalse(normalize_scenario(data)["compiled"]["use"])


class GameTests(unittest.IsolatedAsyncioTestCase):
    async def test_a_game_sends_the_short_description_and_the_block_a_keyword_woke(self):
        llm = FakeLLM()
        s = make_services(llm)
        cid = new_game(s, information={"description": LINES}, compiled=card()["compiled"], lorebook={"entries": []})
        for messages in (await s.engine._story_prompt(cid, s.settings.all(), "I ask about Mirela Dunn."),
                         await self._sent(s, llm, cid, "I ask about Mirela Dunn.")):
            text = "\n".join(m["content"] for m in messages)
            self.assertIn("Never decide what the player does", messages[0]["content"])
            self.assertNotIn("owes money", messages[0]["content"])
            self.assertIn("owes money", text)
            self.assertNotIn("wear green", text)

    async def _sent(self, s, llm, cid, said):
        seen = []
        real = llm.stream_chat

        def spy(messages, **kw):
            seen.append(messages)
            return real(messages, **kw)

        llm.stream_chat = spy
        await collect(s.engine.send(cid, said))
        return seen[0]


if __name__ == "__main__":
    unittest.main()
