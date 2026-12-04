import unittest

from app import canon, pacing
from tests.test_cardextras import play
from tests.test_core import FakeLLM, make_services

STORY = ("The torches gutter along the long stone hall while the recruits file in behind the sergeant, boots loud on "
         "the flagstones and nobody willing to speak first.")


class Thoughts(unittest.TestCase):
    def test_what_only_the_player_can_decide_is_cut(self):
        reply = STORY + " You decide to stay. The sergeant turns.\n\nPart of you wants to run. You feel the cold."
        self.assertEqual(pacing.cut_player_thoughts(reply, "Ada"),
                         STORY + " The sergeant turns.\n\nYou feel the cold.")
        self.assertNotIn("wonders", pacing.cut_player_thoughts(STORY + " Ada wonders why.", "Ada Vale"))

    def test_speech_and_senses_stay_and_so_does_a_reply_with_little_else(self):
        for reply in (STORY + '\n\n"You decide," she says. You decide nothing yet.', STORY + " You see the door.",
                      "You decide to go."):
            self.assertEqual(pacing.cut_player_thoughts(reply, "Ada"), reply)


class Asked(unittest.TestCase):
    LONG = STORY * 3

    def test_a_question_to_the_player_ends_the_reply_to_a_short_message(self):
        written = self.LONG + '\n\n"What is your name?" she asks.\n\nThen the bell'
        self.assertEqual(written[:pacing.asks_player(written, "I nod.")], self.LONG + '\n\n"What is your name?" she asks.')

    def test_not_to_a_long_message_not_too_early_and_not_about_others(self):
        asked = self.LONG + '\n\n"What is your name?" she asks.\n\n'
        self.assertEqual(pacing.asks_player(asked, "I nod. " * 40), 0)
        self.assertEqual(pacing.asks_player('"What is your name?"\n\nx', "I nod."), 0)
        self.assertEqual(pacing.asks_player(self.LONG + '\n\n"Who rang the bell?"\n\n', "I nod."), 0)


class Copies(unittest.TestCase):
    OLD = STORY + "\n\n" + "The dragon lowers her head until the heat of her breath stirs your hair and waits for an answer."
    NEW = ("Morning finds the yard white with frost, and the instructors already pacing between the practice posts "
           "with their wooden blades, calling names from a long list.")

    def test_copied_paragraphs_are_cut(self):
        self.assertEqual(pacing.cut_copied(self.OLD.split("\n\n")[1] + "\n\n" + self.NEW, [self.OLD]), (self.NEW, False))
        self.assertEqual(pacing.cut_copied(self.NEW, [self.OLD]), (self.NEW, False))

    def test_a_reply_that_is_all_copy_is_stale(self):
        self.assertEqual(pacing.cut_copied(self.OLD, [self.OLD]), (self.OLD, True))
        self.assertTrue(pacing.copying(self.OLD + "\n\nThe", [self.OLD]))
        self.assertFalse(pacing.copying(self.OLD, [self.OLD]))


class Slips(unittest.TestCase):
    def test_tagged_notes_leave_the_reply(self):
        self.assertEqual(canon.cut_notes("The door opens.\n\n<GM notes>\n- Cold.\n</GM notes>\n\nShe waits."),
                         "The door opens.\n\nShe waits.")
        self.assertEqual(canon.cut_notes("The door opens.\n\n<GM notes>\n- Cold."), "The door opens.")

    def test_a_doubled_initial_is_put_right(self):
        self.assertEqual(canon.fix_doubled_initials("Nnadia nods to Nadia and Ann.", ["Nadia Vale", "Ann"]),
                         "Nadia nods to Nadia and Ann.")


class InTheTurn(unittest.TestCase):
    def setUp(self):
        self.llm = FakeLLM()
        self.s = make_services(self.llm)
        card = self.s.scenarios.create({"name": "Hall", "description": "A hall."})
        self.conv = self.s.conversations.create(card, player_name="Ada")["id"]

    def last(self):
        return self.s.conversations.list_messages(self.conv)[-1]["content"]

    def test_a_reply_with_nothing_in_it_is_asked_for_again(self):
        replies = ["[[show: x]", "The door opens."]
        inner = self.llm.stream_chat

        async def stream(messages, stop=None, **kw):
            self.llm.reply = replies.pop(0) if replies else self.llm.reply
            async for piece in inner(messages, stop, **kw):
                yield piece

        self.llm.stream_chat = stream
        play(self.s, self.conv, "I knock.")
        self.assertEqual(self.last(), "The door opens.")
        self.assertEqual(replies, [])

    def test_a_copied_reply_is_asked_for_again(self):
        self.llm.reply = Copies.OLD
        play(self.s, self.conv, "I wait.")
        replies = [Copies.OLD, Copies.NEW]
        inner = self.llm.stream_chat

        async def stream(messages, stop=None, **kw):
            self.llm.reply = replies.pop(0) if replies else self.llm.reply
            async for piece in inner(messages, stop, **kw):
                yield piece

        self.llm.stream_chat = stream
        events = play(self.s, self.conv, "I wait longer.")
        self.assertIn({"type": "restart"}, events)
        self.assertEqual(self.last().strip(), Copies.NEW)
        self.assertTrue(any(pacing.AGAIN in c[-1]["content"] for c in self.llm.stream_calls))

if __name__ == "__main__":
    unittest.main()
