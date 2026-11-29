"""Every fixed text on the screen has its Português (Brasil) line: plain JSX text and title/placeholder/label
attributes, matched the way the screen's translator does it (frontend/src/i18n/index.js). Text built from names or
numbers is not checked here."""
import json
import re
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "frontend" / "src"
ATTR = re.compile(r'\b(?:title|placeholder|aria-label|alt)="([^"{}]+)"')
TEXT = re.compile(r"(?<=>)([^<>{}=;()\[\]]*[A-Za-z]{3}[^<>{}=;\[\]]*)(?=</)")
# Names and words that read the same in both languages
SAME = {"Calíope", "English", "Português (Brasil)", "LM Studio", "Hugging Face", "Pollinations.ai", "PixAI", "Aa", "THE END",
        "d4", "d6", "d8", "d10", "d12", "d20", "d100", "Stheno 8B", "SKILL.md", ".caliope", "Tesseract OCR",
        # examples of what to type: the values are the card's own names
        "Battles Today", "Total", "Body, Mana, INT, Divinity", "Body=Martial, Mana=Magic", "duel, spar, aura, sword"}


def missing() -> list[str]:
    data = json.loads((SRC / "i18n" / "pt-BR.json").read_text("utf-8"))
    exact = set(data["exact"])
    patterns = [re.compile("^" + "(.+?)".join(re.escape(p) for p in re.split(r"\{\d\}", en)) + "$", re.S)
                for en, _ in data["patterns"]]

    def known(text: str) -> bool:
        if text in exact or text in SAME or any(p.match(text) for p in patterns):
            return True
        m = re.match(r"^([^A-Za-z\"'(]*)(.*?)([\s:.…!?)·]*)$", text, re.S)
        lead, mid, tail = m.groups()
        return any(x.strip() in exact for x in (lead + mid, mid + tail, mid) if x.strip())

    out = []
    for path in sorted(SRC.rglob("*.jsx")):
        source = path.read_text("utf-8")
        for found in [*ATTR.findall(source), *TEXT.findall(source)]:
            text = " ".join(found.replace("&amp;", "&").split())
            if re.search(r"[A-Za-z]{3}", text) and not known(text) and not text.startswith(("http", "/", "e.g.")):
                out.append(f"{path.name}: {text}")
    return sorted(set(out))


class TranslationTests(unittest.TestCase):
    def test_every_fixed_text_has_a_portuguese_line(self):
        self.assertEqual(missing(), [])


if __name__ == "__main__":
    unittest.main()
