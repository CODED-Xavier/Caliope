"""Measure the real model: a short game and the canon questions, on a COPY of the database.

    .venv\\Scripts\\python.exe tools\\measure.py turns --card "Name of the card" [--server "-fa on"] [--turns 6]
    .venv\\Scripts\\python.exe tools\\measure.py canon --card "Name of the card" [--set temperature=0.5]

Close Calíope first (the model must fit the video card once). Your saves are only read: data/rpg.db is copied to a
temporary folder and everything happens in the copy. The engine runs on its own port and is stopped at the end.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import runtime  # noqa: E402
from app.config import DB_PATH  # noqa: E402
from app.services import Services  # noqa: E402

PORT = 8097
TIMING = re.compile(r"slot print_timing: id\s+(\d+) \|.*?\|\s+(prompt eval|eval) time =\s+([\d.]+) ms /\s+(\d+) tokens")
MOVES = [
    "I look around the room and walk to the registration table.",
    "\"Good morning. My name is {name}, and I'd like to register.\"",
    "\"Thank you. Who else is joining this year?\"",
    "I head to the next place, looking for a seat.",
    "\"Hi there. Is this seat taken?\"",
    "I wait quietly and watch what happens.",
    "\"What do you think about all this?\"",
    "I stay close and keep listening.",
]


def copy_db() -> Path:
    folder = Path(tempfile.mkdtemp(prefix="caliope-measure-"))
    out = folder / "rpg.db"
    src = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    dst = sqlite3.connect(out)
    src.backup(dst)
    src.close()
    dst.close()
    return out


def start_server(settings: dict, extra: str, folder: Path, cache_reuse: str | None, slots: int):
    binary = runtime.server_binary()
    cmd = runtime.build_command(binary, settings["engine_model_path"], int(settings["context_window"]), PORT,
                                str(settings.get("engine_gpu_layers", "auto")), slots=slots)
    if cache_reuse is not None and "--cache-reuse" in cmd:
        cmd[cmd.index("--cache-reuse") + 1] = cache_reuse
    cmd += extra.split()
    log = folder / "server.log"
    handle = open(log, "w", encoding="utf-8", errors="replace")
    proc = subprocess.Popen(cmd, stdout=handle, stderr=subprocess.STDOUT, cwd=str(binary.parent))
    import httpx
    end = time.time() + 300
    while time.time() < end:
        if proc.poll() is not None:
            raise SystemExit("The engine stopped while loading:\n" + log.read_text("utf-8", "replace")[-3000:])
        try:
            if httpx.get(f"http://127.0.0.1:{PORT}/health", timeout=3).status_code == 200:
                return proc, log, " ".join(cmd[1:])
        except httpx.HTTPError:
            pass
        time.sleep(1)
    raise SystemExit("The engine took too long to load.")


def timings(log: Path, start: int) -> list[tuple[int, str, float, int]]:
    text = log.read_text("utf-8", "replace")[start:]
    return [(int(m[1]), m[2], float(m[3]) / 1000, int(m[4])) for m in map(TIMING.search, text.splitlines()) if m]


def new_game(s: Services, card: str, args) -> int:
    row = next((x for x in s.scenarios.list() if x["name"] == card), None)
    if not row:
        raise SystemExit("No card called " + card + ". Cards: " + ", ".join(x["name"] for x in s.scenarios.list()))
    sc = s.scenarios.get(row["id"])
    data = sc["data"]
    folder = Path(__file__).resolve().parent.parent.parent / "card"
    if args.relations:
        data["relations"] = (folder / args.relations).read_text("utf-8")
    if args.scenes:
        parts = re.split(r"=== CENA \d+ ===\n", (folder / args.scenes).read_text("utf-8"))[1:]
        data["default_start"] = {**(data.get("default_start") or {}), "scenes": [p.strip() for p in parts]}
    if args.description:
        data["information"] = {**data.get("information", {}), "description": (folder / args.description).read_text("utf-8")}
    conv = s.conversations.create(sc, player_name=args.name, setup="app",
                                  card_status={"Affiliation": args.affiliation, "Tier": "Adept"})
    return conv["id"]


async def play(s: Services, conv: int, text: str) -> str:
    reply = ""
    async for event in s.engine.send(conv, text):
        if event["type"] == "assistant_message":
            reply = event["message"]["content"]
        elif event["type"] == "error":
            raise SystemExit("Turn failed: " + event["message"])
    pending = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
    if pending:
        await asyncio.wait(pending, timeout=600)
    return reply


async def run(args) -> dict:
    db = copy_db()
    s = Services(db_path=db)
    s.settings.update({"ai_engine": "builtin", "engine_port": PORT, "temperature": 0.0, "top_k": 1,
                       "reply_length": args.reply, "scene_pictures": False})
    for pair in args.set:
        key, value = pair.split("=", 1)
        s.settings.update({key: json.loads(value)})
    proc, log, command = start_server(s.settings.all(), args.server, db.parent, args.cache_reuse, args.slots)
    out: dict = {"command": command, "turns": [], "folder": str(db.parent)}
    try:
        conv = new_game(s, args.card, args)
        if args.mode == "turns":
            mark = 0
            await s.engine.warm(conv)
            out["warm"] = timings(log, mark)
            for i in range(args.turns):
                mark = len(log.read_text("utf-8", "replace"))
                started = time.time()
                reply = await play(s, conv, MOVES[i % len(MOVES)].format(name=args.name))
                got = timings(log, mark)
                out["turns"].append({"seconds": round(time.time() - started, 1), "timings": got, "reply": reply})
                story = [(n, round(t, 1)) for slot, kind, t, n in got if kind == "prompt eval" and slot == 0]
                helpers = [(n, round(t, 1)) for slot, kind, t, n in got if kind == "prompt eval" and slot != 0]
                print(f"turn {i + 1}: story read (tokens, s) turn {story[:1]} warm-up {story[1:]} | helpers {helpers} | total "
                      f"{out['turns'][-1]['seconds']}s", flush=True)
        else:
            facts = json.loads((Path(__file__).resolve().parent.parent.parent / "card" / "canon.json").read_text("utf-8"))
            passed = 0
            for fact in facts["facts"]:
                mark = len(s.conversations.list_messages(conv))
                async for event in s.engine.send(conv, "/" + fact["ask"]):
                    if event["type"] == "error":
                        raise SystemExit(event["message"])
                answer = next((m["content"] for m in reversed(s.conversations.list_messages(conv)[mark:])
                               if m["role"] == "assistant"), "")
                ok = all(re.search(p, answer, re.I) for p in fact.get("answer_has", [])) and not any(
                    re.search(p, answer, re.I) for p in fact.get("answer_not", []))
                passed += ok
                out["turns"].append({"n": fact["n"], "ok": ok, "answer": answer})
                print(f"{fact['n']:>2} {'PASS' if ok else 'FAIL'}  {fact['ask']}\n      {answer.strip()[:400]}", flush=True)
            out["passed"] = passed
            print(f"canon: {passed} of {len(facts['facts'])} (checked by words: read the answers too)")
    finally:
        proc.terminate()
        proc.wait(20)
        s.db.close()
        shutil.copy(log, Path(args.out).with_suffix(".log")) if args.out else None
    if args.out:
        Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("mode", choices=["turns", "canon"])
    p.add_argument("--card", required=True)
    p.add_argument("--turns", type=int, default=6)
    p.add_argument("--name", default="Aria")
    p.add_argument("--affiliation", default="Magic Department")
    p.add_argument("--reply", default="short")
    p.add_argument("--server", default="", help="extra llama-server options, e.g. '-fa on'")
    p.add_argument("--cache-reuse", default=None)
    p.add_argument("--slots", type=int, default=runtime.SLOTS)
    p.add_argument("--set", action="append", default=[], help="setting=json, e.g. temperature=0.6")
    p.add_argument("--relations", default="", help="file in card/ used as the card's ties table")
    p.add_argument("--scenes", default="", help="file in card/ used as the default start's scenes")
    p.add_argument("--description", default="", help="file in card/ used as the card's description")
    p.add_argument("--out", default="", help="write the full result (JSON) here")
    sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(run(p.parse_args()))


if __name__ == "__main__":
    main()
