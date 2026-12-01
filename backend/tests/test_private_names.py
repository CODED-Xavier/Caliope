"""No name from the owner's personal cards may be in a file Git tracks.

The names themselves are private, so they live in backend/data/private_names.txt (ignored by Git).
The test is skipped where that file does not exist (CI, another machine).

One entry per line: `Name` (whole word, any case), `=Name` (whole word, exact case, for names that are
also ordinary words), `*Name` (anywhere, even inside another word). `#` starts a comment.
"""

import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LIST = ROOT / "backend" / "data" / "private_names.txt"
BINARY = (".png", ".ico", ".jpg", ".jpeg", ".webp", ".gif", ".gguf", ".zip")
# A letter on either side means another word; "_", "-", digits and punctuation do not.
# So does an escape written in source ("\nName", r"\bName").
LEFT, RIGHT = r"(?:(?<![^\W\d_])|(?<=\\[nrtb]))", r"(?![^\W\d_])"


def pattern_for(entry):
    if entry.startswith("*"):
        return re.compile(re.escape(entry[1:]), re.IGNORECASE)
    if entry.startswith("="):
        return re.compile(LEFT + re.escape(entry[1:]) + RIGHT)
    return re.compile(LEFT + re.escape(entry) + RIGHT, re.IGNORECASE)


def patterns(text):
    entries = (line.strip() for line in text.splitlines())
    return [pattern_for(e) for e in entries if e and not e.startswith("#")]


def tracked_files():
    try:
        out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return []
    return [name for name in out.stdout.decode("utf-8").split("\0") if name]


class PrivateNames(unittest.TestCase):
    def test_matching_rules(self):
        plain, exact, inside = patterns("# c\nZorblat\n=Quim\n*Vexor")
        self.assertTrue(plain.search("the zorblat_file"))
        self.assertFalse(plain.search("zorblatting"))
        self.assertTrue(exact.search("Quim's"))
        self.assertFalse(exact.search("quim"))
        self.assertTrue(inside.search("loadVexorPreset"))

    def test_no_private_name_in_tracked_files(self):
        if not LIST.is_file():
            self.skipTest("no backend/data/private_names.txt on this machine")
        files = tracked_files()
        if not files:
            self.skipTest("not a Git checkout")
        wanted = patterns(LIST.read_text(encoding="utf-8-sig"))
        self.assertTrue(wanted, "backend/data/private_names.txt is empty")
        found = []
        for name in files:
            path = ROOT / name
            text = ""
            if path.is_file() and not name.lower().endswith(BINARY):
                text = path.read_text(encoding="utf-8", errors="ignore")
            for number, line in enumerate([name, *text.splitlines()]):
                if any(p.search(line) for p in wanted):
                    found.append(f"{name}:{number}")  # 0 = the file's own name; the name is not printed
        self.assertEqual(found, [], "private card names in tracked files (file:line)")


if __name__ == "__main__":
    unittest.main()
