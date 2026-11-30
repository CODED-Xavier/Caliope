"""Try the Challenging combat style without the game: what the app decides and what the AI would be told.

    .venv\\Scripts\\python.exe tools\\fight_try.py --card "Name of the card" --npc "A character's name"
    ... [--set "Body=C+" --set "Tier=Expert (Low)"] [--say "I attack {npc}." --say "[Moon Cut] at {npc}!"]

Your saves are only READ (data/rpg.db): the fight happens in memory, no model or video card is used and nothing is
written. The card's rule sets marked "in fights" are treated as applied by the app. Without --npc, the characters
whose power the app can read are listed.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import cardstats, combat  # noqa: E402
from app.config import DB_PATH  # noqa: E402
from app.util import estimate_tokens  # noqa: E402

MOVES = ["I attack {npc}.", "I slash again.", "I feint to the left and strike.",
         "[Crescent Cut] with everything I have!", "I step back and catch my breath.", "I yield."]


def read(sql: str, args: tuple = ()) -> list[tuple]:
    db = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    try:
        return db.execute(sql, args).fetchall()
    finally:
        db.close()


def starting_sheet(stats: dict, typed: list[str]) -> dict[str, str]:
    """Every stat at its default (tiers together in the field named like their group), then what was typed."""
    sheet: dict[str, str] = {}
    for s in stats["stats"]:
        if s["kind"] == "ladder" and s["group"].lower() == "tier":
            sheet["Tier"] = "; ".join(filter(None, [sheet.get("Tier"), f"{s['name']}: {s['default']}"]))
        else:
            sheet[s["name"]] = str(s["default"])
    sheet.update(dict(x.split("=", 1) for x in typed if "=" in x))
    return sheet


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--card", default="", help="part of the card's name (default: the first card with stats)")
    ap.add_argument("--npc", default="")
    ap.add_argument("--set", action="append", default=[], dest="sheet", metavar="Field=value")
    ap.add_argument("--say", action="append", default=[], help="a player message; {npc} is the opponent")
    args = ap.parse_args()

    cards = [(name, json.loads(data)) for name, data in read("SELECT name, data FROM scenarios ORDER BY name")]
    found = next(((n, d) for n, d in cards if args.card.lower() in n.lower() and cardstats.normalize(d.get("card_stats"))), None)
    if not found:
        sys.exit("No card with stats found. Fill them in the card editor (Stats) first.")
    name, scenario = found
    stats = cardstats.normalize(scenario["card_stats"])
    npcs = scenario.get("npcs") or []

    area = combat.area(stats)
    print(f"Card: {name}\n\nSources of each axis (guessed unless the card wrote them):")
    for axis, sources in area["axes"].items():
        print(f"  {axis}: " + ("; ".join(" + ".join(x for x in (s["stat"], s["tier"], s["talent"]) if x) for s in sources) or "none"))

    if not args.npc:
        print("\nCharacters whose power the app can read (use --npc):")
        for n in npcs:
            values = combat.read_values(stats, f"{n.get('description', '')}\n{n.get('personality', '')}")
            if values:
                print(f"  {n['name']}: " + ", ".join(f"{k} {v}" for k, v in values.items()))
        return

    opponent = next((n for n in npcs if args.npc.lower() in n["name"].lower()), None)
    if not opponent:
        sys.exit(f'No character called "{args.npc}" in this card.')

    ids = scenario.get("rulebooks") or []
    held = [(n, text) for n, text, applies in read(
        f"SELECT name, house_rules, applies FROM rulebooks WHERE id IN ({','.join('?' * len(ids)) or 'NULL'})", tuple(ids))
        if applies == "fights"]
    scenario["card_stats"] = {**stats, "combat": {**(stats.get("combat") or {}), "style": "challenging",
                                                  "held_rules": [n for n, _ in held]}}
    state = {"card_status": starting_sheet(stats, args.sheet), "player": {"name": "You"}}
    print("\nYour sheet in this test: " + " | ".join(f"{k}: {v}" for k, v in state["card_status"].items()))
    for n, text in held:
        print(f'Rule set held back while the style is on: "{n}" (about {estimate_tokens(text or "")} tokens saved per fight turn)')

    first = next((w for w in opponent["name"].split() if w.lower() not in combat.TITLES), opponent["name"])
    for said in args.say or MOVES:
        said = said.replace("{npc}", first)
        _, faded = combat.turn(scenario, state, npcs, said)
        fight = state.get("fight") or {}
        print(f"\n{'=' * 70}\nYou: {said}")
        if faded:
            print(faded)
        if not fight.get("active"):
            print("(no fight)")
            continue
        verdict = fight.get("verdict") or {}
        print(f"App: exchange {fight['exchanges']}, opening {fight['opening']}/{fight['need']}, strain {fight['strain']}/3, "
              f"{verdict.get('hit') or 'no attack'}, may end: {'yes' if combat.may_end(scenario, state) else 'not yet'}")
        block = combat.prompt_text(scenario, state, npcs)
        print(f"--- what the AI is told (about {estimate_tokens(block)} tokens) ---\n{block}")


if __name__ == "__main__":
    main()
