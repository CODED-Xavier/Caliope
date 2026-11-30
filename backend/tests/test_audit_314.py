"""Audit 3.14, stage A: re-send pays again, a summary never keeps a removed reply, sane numbers, clear errors."""
import unittest

from app import guard

from tests.test_core import collect, make_services


def game(s):
    cid = s.conversations.create(s.scenarios.create({"name": "T", "kind": "roleplay"}))["id"]
    st = s.conversations.get_state(cid)
    st["resources"] = {"Mana": {"current": 10, "max": 10, "regen": {}}}
    st["abilities"] = [{"id": "a1", "name": "Soul Forge", "costs": {"Mana": 3}, "kind": "effect", "description": "x"}]
    s.conversations.save_state(cid, st)
    return cid


class Resend(unittest.IsolatedAsyncioTestCase):
    async def test_a_named_skill_is_paid_again(self):
        s = make_services()
        s.settings.update({"auto_summary": False})
        cid = game(s)
        mana = lambda: s.conversations.get_state(cid)["resources"]["Mana"]["current"]
        await collect(s.engine.send(cid, "I use Soul Forge"))
        mine = [m for m in s.conversations.list_messages(cid) if m["role"] == "user"][-1]
        await collect(s.engine.resend(cid, mine["id"], "I use Soul Forge again"))
        self.assertEqual(mana(), 7)
        await collect(s.engine.resend(cid, mine["id"], "I only wait"))
        self.assertEqual(mana(), 10)
        self.assertNotIn("skills_used", s.conversations.get_message(mine["id"])["meta"])
        await collect(s.engine.resend(cid, mine["id"], "I use Soul Forge"))
        self.assertEqual(mana(), 7)
        s.engine.undo(cid)
        self.assertEqual(mana(), 10)


class Summary(unittest.IsolatedAsyncioTestCase):
    async def test_undo_drops_a_summary_that_told_the_removed_reply(self):
        s = make_services()
        s.settings.update({"auto_summary": False})
        cid = game(s)
        await collect(s.engine.send(cid, "I wait"))
        s.conversations.set_summary(cid, "- old line", s.conversations.last_message(cid)["id"])
        s.engine.undo(cid)
        self.assertEqual(s.conversations.get(cid)["summary"], "")


class Numbers(unittest.TestCase):
    def test_settings_stay_inside_their_limits(self):
        s = make_services()
        s.settings.update({"context_window": 0, "recent_rounds": -4, "top_p": 9})
        got = s.settings.all()
        self.assertEqual((got["context_window"], got["recent_rounds"], got["top_p"]), (1024, 1, 1))

    def test_a_repeated_name_is_explained(self):
        s = make_services()
        cid = game(s)
        s.conversations.add_npc(cid, "Ann")
        other = s.conversations.add_npc(cid, "Bia")
        with self.assertRaisesRegex(ValueError, "already a character"):
            s.conversations.update_npc(other["id"], name="ann")
        self.assertEqual(s.conversations.update_npc(other["id"], name="Bia")["name"], "Bia")

    def test_a_title_is_not_a_name(self):
        self.assertFalse(guard.warnings('The says nothing.', hidden=["The Dean"]))
        self.assertTrue(guard.warnings('Dean says "Wait."', hidden=["The Dean"]))


if __name__ == "__main__":
    unittest.main()
