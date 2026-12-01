"""M8, the reply guard: absent characters speaking and powers that are not on the sheet (a warning only)."""
import unittest

from app import guard

from tests.test_core import collect, make_services

HERE = "Not here: Vesna speaks, but you took them out of the scene"


class TakenOut(unittest.TestCase):
    def test_someone_you_took_out_speaks(self):
        for reply in ('Vesna: "Wait."', '"Wait," says Vesna.', "Vesna pergunta: o que foi?", "**Vesna:** Wait."):
            self.assertIn(HERE, guard.warnings(reply, taken_out=["Vesna"]), reply)

    def test_being_mentioned_is_fine(self):
        self.assertEqual(guard.warnings('"Vesna is gone," says Wren.', taken_out=["Vesna"]), [])


class Powers(unittest.TestCase):
    def warn(self, reply, owned=("Crimson Fang",)):
        return guard.warnings(reply, powers=list(owned))

    def test_a_power_you_do_not_have(self):
        for reply, name in (("You cast Frozen Nova at the wall.", "Frozen Nova"), ("You unleash 『Shadow Step』.", "Shadow Step"),
                            ("Você conjura Chama Azul.", "Chama Azul")):
            self.assertEqual(self.warn(reply), [f"Not on your sheet: {name}"], reply)

    def test_what_you_have_and_plain_words_are_fine(self):
        for reply in ("You cast Crimson Fang.", "You use the Library as cover.", "You activate your senses.",
                      '"If you cast Frozen Nova, run," says Wren.', "She casts Frozen Nova."):
            self.assertEqual(self.warn(reply, ("Crimson Fang", "Library")), [], reply)

    def test_no_sheet_no_warning(self):
        self.assertEqual(self.warn("You cast Frozen Nova.", ()), [])


class InTheGame(unittest.IsolatedAsyncioTestCase):
    async def test_both_warnings_show_under_the_reply(self):
        s = make_services()
        data = {"name": "Guard test", "mode": "gm_world", "features": {"tracker": "off"},
                "resources": [{"name": "Mana", "max": 10}], "abilities": [{"name": "Crimson Fang"}], "npcs": [{"name": "Vesna"}, {"name": "Wren"}]}
        cid = s.conversations.create(s.scenarios.create(data))["id"]
        s.engine.edit_scene(cid, remove="Vesna")
        s.engine.llm.reply = 'You cast Frozen Nova. Vesna: "Stop!"'
        await collect(s.engine.send(cid, "I look around."))
        warnings = s.conversations.list_messages(cid)[-1]["meta"].get("guard_warnings")
        self.assertEqual(warnings, [HERE, "Not on your sheet: Frozen Nova"])


if __name__ == "__main__":
    unittest.main()
