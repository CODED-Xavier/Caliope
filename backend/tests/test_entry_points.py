"""The programs you start must at least import: Play.bat's launcher, Caliope.exe's entry and the exe builder."""
import importlib
import unittest


class EntryPointTests(unittest.TestCase):
    def test_every_entry_point_imports(self):
        for name in ("launcher", "desktop", "build_exe"):
            with self.subTest(name):
                self.assertTrue(callable(importlib.import_module(name).main))


if __name__ == "__main__":
    unittest.main()
