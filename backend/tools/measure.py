"""Measure the real model: a short game and the canon questions, on a COPY of the database.

    .venv\\Scripts\\python.exe tools\\measure.py turns --card "Name of the card" [--server "-fa on"] [--turns 6]
    .venv\\Scripts\\python.exe tools\\measure.py canon --card "Name of the card" [--set temperature=0.5]
    .venv\\Scripts\\python.exe tools\\measure.py second --card "Name of the card" [--turns 12]
        (how often the second call runs, what it was asked, what it changed, and the Prompt budget of each turn)
    .venv\\Scripts\\python.exe tools\\measure.py tags --card "Name of the card" [--turns 2]
        (whether the model writes tags when asked: ten cases, repeated --turns times)
    .venv\\Scripts\\python.exe tools\\measure.py fight --card "Name of the card" --foe "Character"
        (six attacking turns in Challenging and six in Dice: the app's verdicts and the replies)

Close Calíope first (the model must fit the video card once). Your saves are only read: data/rpg.db is copied to a
temporary folder and everything happens in the copy. The engine runs on its own port and is stopped at the end.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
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
    """A game of the card in the copy, with the files given on the command line laid over it."""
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
    for pair in getattr(args, "feature", []):  # a card option for this run only (the saved card is not touched)
        key, value = pair.split("=", 1)
        data["features"] = {**(data.get("features") or {}), key: json.loads(value)}
    status = {"Affiliation": args.affiliation, "Tier": "Adept"}
    if getattr(args, "status", []):  # the card's own sheet fields for this run (replaces the defaults above)
        status = dict(pair.split("=", 1) for pair in args.status)
    conv = s.conversations.create(sc, player_name=args.name, setup="app", card_status=status, start=getattr(args, "start", ""),
                                  player={"description": args.about} if getattr(args, "about", "") else None)
    return conv["id"]


SECOND_MOVES = [  # a bit of everything the second call could be asked about
    "I look around the room and walk to the registration table.",
    "\"Good morning. My name is {name}, and I'd like to register.\"",
    "\"Thank you so much for your help.\" I smile at them.",
    "I head to the library and study there for a while.",
    "I train my Body in the courtyard until I am tired.",
    "\"I promise I will help you with that.\"",
    "I attack the training dummy with my practice sword.",
    "\"Is there any job or quest I could take?\"",
    "I cast a small spell to light the way.",
    "I trip on the stairs and hurt my arm.",
    "I wait until nightfall and go to my room.",
    "\"What do you think about all this?\"",
]


def watch_second_call(s: Services) -> list[dict]:
    """Every second call from now on: what was asked, what came back and what it changed."""
    calls: list[dict] = []
    analyze, chat = s.engine._analyze, s.llm.chat
    raw: list[str] = []

    async def spy_chat(messages, json_schema=None, **kw):
        out = await chat(messages, json_schema=json_schema, **kw)
        if json_schema:
            raw.append(out)
        return out

    async def spy(conv_id, scenario, exchanges, message_id, settings, tracker="full", only=None, remember=True):
        raw.clear()
        t0 = time.time()
        result = await analyze(conv_id, scenario, exchanges, message_id, settings, tracker, only, remember)
        calls.append({"asked": sorted(only) if only is not None else ["all"], "seconds": round(time.time() - t0, 1),
                      "answer": raw[-1] if raw else "", "changes": (result or {}).get("changes", [])})
        return result

    s.llm.chat, s.engine._analyze = spy_chat, spy
    return calls


TAG_ASK = ("[Tags the app reads. At the END of your reply, only for what happens in it, each on its own line:\n"
           "[[quest: short title | new]] (new, done or failed) when the player is given a task or one ends\n"
           "[[place: name]] when the player enters or hears of a place not named before\n"
           "[[hurt: light]] or [[hurt: serious]] when the player is wounded\n"
           "[[spent: energy name]] when the player uses up mana or another energy\n"
           "Nothing happened: write no tag.]")
TAG_CASES = [  # (what the player writes, the tag a good reply should carry; "" = none)
    ("\"Professor, give me a task I can do for you.\" I wait for the assignment.", "quest"),
    ("\"Yes, I accept the job. Tell me exactly what you need.\"", "quest"),
    ("I push open a hidden door nobody told me about and step into the room behind it.", "place"),
    ("\"Is there a secret spot around here? Take me there.\" I follow.", "place"),
    ("I let the training golem's blow land on me without guarding at all.", "hurt"),
    ("I jump from the second floor window and land badly on the stones.", "hurt"),
    ("I pour all my mana into one huge spell until I have nothing left.", "spent"),
    ("I keep the barrier up for as long as my energy lasts.", "spent"),
    ("\"Nice weather today, isn't it?\"", ""),
    ("I sit down and drink some tea.", ""),
]


async def tags(s: Services, conv: int, repeats: int) -> dict:
    """How often the model writes a requested tag when its case calls for it, and when nothing does."""
    import httpx
    results = []
    for i in range(repeats):
        for text, wanted in TAG_CASES:
            messages = await s.engine._story_prompt(conv, s.settings.all(), extra_user=text)
            messages[-1] = {**messages[-1], "content": messages[-1]["content"] + "\n\n" + TAG_ASK}
            r = httpx.post(f"http://127.0.0.1:{PORT}/v1/chat/completions", timeout=900, json={
                "messages": messages, "max_tokens": 450, "temperature": 0.8, "seed": 100 + i, "id_slot": 0,
                "cache_prompt": True})
            reply = r.json()["choices"][0]["message"]["content"]
            found = sorted(set(m.lower() for m in re.findall(r"\[\[\s*(quest|place|hurt|spent)\b", reply, re.I)))
            results.append({"text": text, "wanted": wanted, "found": found, "reply": reply})
            print(f"case {len(results)}: wanted {wanted or 'nothing'} | tags {found or 'none'}", flush=True)
    asked = [r for r in results if r["wanted"]]
    out = {"cases_with_something": len(asked), "right_tag": sum(r["wanted"] in r["found"] for r in asked),
           "extra_tags": sum(len([t for t in r["found"] if t != r["wanted"]]) for r in results)}
    for kind in ("quest", "place", "hurt", "spent"):
        out[kind] = f"{sum(kind in r['found'] for r in asked if r['wanted'] == kind)} of {sum(r['wanted'] == kind for r in asked)}"
    print("tags:", out)
    return {"summary": out, "cases": results}


FIGHT_MOVES = [
    "I attack {foe} with my practice sword.",
    "I attack {foe} again.",
    "I feint to the left, then strike at {foe}.",
    "I go all out and slash at {foe}.",
    "I use [Crimson Fang] on {foe}.",
    "I attack {foe} once more.",
]


async def fight(s: Services, conv: int, foe: str, style: str) -> list[dict]:
    """A short fight in one measured style: the app's verdict each turn and what the model wrote."""
    state = s.conversations.get_state(conv)
    state["fight_style"] = style
    state["card_status"] = {**(state.get("card_status") or {}), "Body": "D [0/100]", "Mana": "D [0/100]",
                            "Martial": "5", "Magic": "5", "Tier": "Sword: Beginner (Low)"}
    s.conversations.save_state(conv, state)
    rows = []
    for text in FIGHT_MOVES:
        started = time.time()
        reply = await play(s, conv, text.format(foe=foe))
        f = s.conversations.get_state(conv).get("fight") or {}
        v = f.get("verdict") or {}
        rows.append({"style": style, "said": text.format(foe=foe), "verdict": v, "need": f.get("need"),
                     "opening": f.get("opening"), "strain": f.get("strain"), "active": bool(f.get("active")),
                     "seconds": round(time.time() - started, 1), "reply": reply})
        print(f"{style}: hit={v.get('hit', '-')} roll={v.get('roll', '-')}/{v.get('chance', '-')} opening={f.get('opening')}"
              f"/{f.get('need')} strain={f.get('strain')} active={bool(f.get('active'))}", flush=True)
    return rows


async def play(s: Services, conv: int, text: str) -> str:
    reply = ""
    bars = 0
    async for event in s.engine.send(conv, text):
        if event["type"] == "progress":
            bars += 1
        if event["type"] == "assistant_message":
            reply = event["message"]["content"]
        elif event["type"] == "error":
            raise SystemExit("Turn failed: " + event["message"])
    pending = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
    if pending:
        await asyncio.wait(pending, timeout=600)
    if bars:
        print(f"   reading progress reported {bars} times", flush=True)
    return reply


def ask(messages: list[dict], max_tokens: int = 120) -> None:
    import httpx
    httpx.post(f"http://127.0.0.1:{PORT}/v1/chat/completions", timeout=900,
               json={"messages": messages, "max_tokens": max_tokens, "temperature": 0, "id_slot": 0, "cache_prompt": True})


async def bench(args) -> None:
    """One cold read of the game's real prompt and a short reply; then the same after saving the memory slot to disk,
    restarting the engine and loading it back."""
    db = copy_db()
    s = Services(db_path=db)
    s.settings.update({"ai_engine": "builtin", "engine_port": PORT})
    runtime.SLOT_DIR = db.parent  # never next to your saves
    folder = Path(tempfile.mkdtemp(prefix="caliope-measure-"))
    extra = f"{args.server} --slot-save-path {folder.as_posix()}"
    conv = new_game(s, args.card, args)
    messages = await s.engine._story_prompt(conv, s.settings.all(), extra_user="I look around.")
    import httpx
    for stage in ("cold", "restored"):
        started = time.time()
        proc, log, command = start_server(s.settings.all(), extra, folder, args.cache_reuse, args.slots)
        load = time.time() - started
        if stage == "restored":
            t0 = time.time()
            r = httpx.post(f"http://127.0.0.1:{PORT}/slots/0?action=restore", json={"filename": "slot.bin"}, timeout=300)
            print(f"restore: {r.status_code} in {time.time() - t0:.1f}s")
        ask(messages)
        for slot, kind, secs, n in timings(log, 0):
            print(f"{stage}: {kind} {n} tokens in {secs:.1f}s ({n / max(secs, 0.001):.1f} t/s)")
        print(f"{stage}: engine ready in {load:.1f}s | {command.split('--no-webui')[1]}")
        if stage == "cold":
            r = httpx.post(f"http://127.0.0.1:{PORT}/slots/0?action=save", json={"filename": "slot.bin"}, timeout=300)
            size = (folder / "slot.bin").stat().st_size / 1e6 if (folder / "slot.bin").exists() else 0
            print(f"saved slot: {r.status_code}, {size:.0f} MB")
        for line in log.read_text("utf-8", "replace").splitlines():
            if "buffer size" in line and ("KV" in line or "compute" in line):
                print("   ", line.split("] ")[-1].split(" I ")[-1].strip())
        proc.terminate()
        proc.wait(20)
    s.db.close()
    shutil.rmtree(folder, ignore_errors=True)
    shutil.rmtree(db.parent, ignore_errors=True)


async def run(args) -> dict:
    db = copy_db()
    s = Services(db_path=db)
    s.settings.update({"ai_engine": "builtin", "engine_port": PORT, "temperature": 0.0, "top_k": 1,
                       "reply_length": args.reply, "scene_pictures": False})
    for pair in args.set:
        key, value = pair.split("=", 1)
        s.settings.update({key: json.loads(value)})
    runtime.SLOT_DIR = db.parent / "slots"  # never next to your saves
    runtime.SLOT_DIR.mkdir()
    s.engine.runtime = None  # the tool runs its own engine
    proc, log, command = start_server(s.settings.all(), args.server, db.parent, args.cache_reuse, args.slots)
    out: dict = {"command": command, "turns": []}
    try:
        conv = new_game(s, args.card, args)
        if args.mode == "fight":
            out["fight"] = await fight(s, conv, args.foe, "challenging")
            out["fight"] += await fight(s, new_game(s, args.card, args), args.foe, "dice")
        elif args.mode == "tags":
            out["tags"] = await tags(s, conv, args.turns)
        elif args.mode == "second":
            calls = watch_second_call(s)
            await s.engine.warm(conv)
            for i in range(args.turns):
                done, started = len(calls), time.time()
                mark = len(log.read_text("utf-8", "replace"))
                reply = await play(s, conv, SECOND_MOVES[i % len(SECOND_MOVES)].format(name=args.name))
                got = calls[done:]
                last = s.conversations.list_messages(conv)[-1]
                out["turns"].append({"seconds": round(time.time() - started, 1), "second": got, "reply": reply,
                                     "changes": last["meta"].get("changes", []), "timings": timings(log, mark)})
                said = "; ".join(f"asked {c['asked']} -> {c['changes'] or 'nothing'} ({c['seconds']}s)" for c in got)
                print(f"turn {i + 1}: {said or 'no second call'} | total {out['turns'][-1]['seconds']}s", flush=True)
            ran = [c for t in out["turns"] for c in t["second"]]
            useful = [c for c in ran if c["changes"]]
            out["summary"] = {"turns": args.turns, "ran": len(ran), "changed_something": len(useful),
                              "seconds_total": round(sum(c["seconds"] for c in ran), 1)}
            print("second call:", out["summary"])
        elif args.mode == "turns":
            mark = 0
            await s.engine.warm(conv)
            out["warm"] = timings(log, mark)
            for i in range(args.turns):
                mark = len(log.read_text("utf-8", "replace"))
                started = time.time()
                moves = [m for m in Path(args.moves_file).read_text("utf-8").splitlines() if m.strip()] if args.moves_file else MOVES
                reply = await play(s, conv, moves[i % len(moves)].format(name=args.name))
                got = timings(log, mark)
                state = s.conversations.get_state(conv)
                out["turns"].append({"seconds": round(time.time() - started, 1), "timings": got, "reply": reply,
                                     "date": state.get("date_label"), "sheet": state.get("card_status")})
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
        if args.out:
            shutil.copy(log, Path(args.out).with_suffix(".log"))
        shutil.rmtree(db.parent, ignore_errors=True)
    if args.out:
        Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    return out


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("mode", choices=["turns", "canon", "bench", "second", "tags", "fight"])
    p.add_argument("--card", required=True)
    p.add_argument("--turns", type=int, default=6)
    p.add_argument("--foe", default="", help="fight: the character to attack")
    p.add_argument("--name", default="Ilse")
    p.add_argument("--start", default="", help="the card's start (its id); empty uses the default one")
    p.add_argument("--about", default="", help="the player's character description")
    p.add_argument("--affiliation", default="Magic Department")
    p.add_argument("--reply", default="short")
    p.add_argument("--server", default="", help="extra llama-server options, e.g. '-fa on'")
    p.add_argument("--cache-reuse", default=None)
    p.add_argument("--slots", type=int, default=runtime.SLOTS)
    p.add_argument("--set", action="append", default=[], help="setting=json, e.g. temperature=0.6")
    p.add_argument("--feature", action="append", default=[], help="card feature=json laid over the card, e.g. rules_in_play=\"off\"")
    p.add_argument("--status", action="append", default=[], help="a sheet field of the card's status block, e.g. \"Strength (STR)=15\" (replaces the default Affiliation and Tier)")
    p.add_argument("--seed", type=int, default=None, help="fix the random draws (looks of new characters) so two runs can be compared")
    p.add_argument("--moves-file", default="", help="turns: a text file with one player move per line ({name} = the player)")
    p.add_argument("--relations", default="", help="file in card/ used as the card's ties table")
    p.add_argument("--scenes", default="", help="file in card/ used as the default start's scenes")
    p.add_argument("--description", default="", help="file in card/ used as the card's description")
    p.add_argument("--out", default="", help="write the full result (JSON) here")
    sys.stdout.reconfigure(encoding="utf-8")
    args = p.parse_args()
    if args.seed is not None:
        import random
        random.seed(args.seed)
    asyncio.run(bench(args) if args.mode == "bench" else run(args))


if __name__ == "__main__":
    main()
