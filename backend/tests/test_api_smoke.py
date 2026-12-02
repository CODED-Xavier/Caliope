"""The web server itself: main.py imports, its routes exist, the local-only guard holds.
Called straight through ASGI (no network, no extra packages); skipped where FastAPI isn't installed."""
import asyncio
import importlib.util
import json
import unittest

from tests.test_core import make_services, new_game

HAS_WEB = importlib.util.find_spec("fastapi") is not None


async def call(app, method: str, path: str, body=None, host: str = "127.0.0.1:8000", origin: str | None = None):
    """One request through the app; returns (status, parsed JSON or text)."""
    raw = json.dumps(body).encode() if body is not None else b""
    path, _, query = path.partition("?")
    headers = [(b"host", host.encode()), (b"content-type", b"application/json"), (b"content-length", str(len(raw)).encode())]
    if origin:
        headers.append((b"origin", origin.encode()))
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method, "scheme": "http",
             "path": path, "raw_path": path.encode(), "query_string": query.encode(), "headers": headers,
             "client": ("127.0.0.1", 5000), "server": ("127.0.0.1", 8000), "root_path": ""}
    sent = {"done": False}
    out = {"status": 0, "body": b""}

    async def receive():
        if not sent["done"]:
            sent["done"] = True
            return {"type": "http.request", "body": raw, "more_body": False}
        await asyncio.sleep(3600)
        return {"type": "http.disconnect"}

    async def send(msg):
        if msg["type"] == "http.response.start":
            out["status"] = msg["status"]
        elif msg["type"] == "http.response.body":
            out["body"] += msg.get("body", b"")

    await app(scope, receive, send)
    try:
        return out["status"], json.loads(out["body"] or b"null")
    except ValueError:
        return out["status"], out["body"].decode(errors="replace")


@unittest.skipUnless(HAS_WEB, "FastAPI is not installed here")
class ApiSmokeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from app import main
        self.main = main
        self.s = make_services()
        main.app.state.svc = self.s
        main.app.state.tasks = set()

    def test_routes_exist(self):
        paths = {getattr(r, "path", "") for r in self.main.app.routes}
        for p in ("/api/health", "/api/conversations/{conv_id}/systems", "/api/conversations/{conv_id}/refresh-card",
                  "/api/conversations/{conv_id}/arsenal"):
            self.assertIn(p, paths)
        for p in paths:  # the removed tabletop mode
            self.assertNotRegex(p, r"/(character|combat|bestiary|adventure|library/5e|maps)(/|$)")

    async def test_only_this_pc(self):
        status, _ = await call(self.main.app, "GET", "/api/settings", host="evil.example")
        self.assertEqual(status, 403)
        status, _ = await call(self.main.app, "POST", "/api/conversations", {"scenario_id": 1}, origin="https://evil.example")
        self.assertEqual(status, 403)
        status, body = await call(self.main.app, "GET", "/api/settings")
        self.assertEqual(status, 200)
        self.assertIn("ui_language", body)

    async def test_provider_limits_and_the_window_of_each_engine(self):
        status, body = await call(self.main.app, "GET", "/api/provider-limits/groq")
        self.assertEqual(status, 200)
        self.assertEqual(body["models"][0]["suggested_window"], 5632)
        status, _ = await call(self.main.app, "GET", "/api/provider-limits/nope")
        self.assertEqual(status, 404)
        status, body = await call(self.main.app, "PUT", "/api/settings", {"ai_engine": "groq", "window_groq": 4096})
        self.assertEqual((status, body["context_window"]), (200, 4096))
        status, body = await call(self.main.app, "PUT", "/api/settings", {"ai_engine": "lmstudio"})
        self.assertEqual((status, body["context_window"]), (200, 8192))

    async def test_bad_bodies_are_refused_not_crashed(self):
        app = self.main.app
        cid = new_game(self.s, kind="adventure")
        for method, path, body in (("POST", "/api/conversations", {"scenario_id": {"x": 1}}),
                                   ("POST", f"/api/conversations/{cid}/pay", {"amount": {"x": 1}}),
                                   ("POST", f"/api/conversations/{cid}/fork", {})):
            status, _ = await call(app, method, path, body)
            self.assertLess(status, 500, path)


    async def test_start_screen_sheets_answer(self):
        sheet = {"stats": [{"key": "Path", "kind": "choice", "options": ["Knight"], "start": "Knight",
                            "extra_options": {"Night route": ["Smuggler"]}}]}
        cid = new_game(self.s, systems=sheet, starts=[{"id": "dark", "name": "Night route", "opening": "Dark."}])
        sid = self.s.conversations.get(cid)["scenario_id"]
        status, body = await call(self.main.app, "POST", f"/api/scenarios/{sid}/systems/try", {"start": "dark"})
        self.assertEqual(status, 200)
        self.assertEqual(body["systems"]["stats"][0]["options"], ["Knight", "Smuggler"])
        status, _ = await call(self.main.app, "GET", f"/api/scenarios/{sid}/start-sheet?start=dark")
        self.assertEqual(status, 200)

    async def test_update_from_card_keeps_your_own_skills(self):
        cid = new_game(self.s, kind="roleplay", resources=[{"name": "Mana", "max": 10}], abilities=[])
        sc = self.s.scenarios.get(self.s.conversations.get(cid)["scenario_id"])
        state = self.s.conversations.get_state(cid)
        state["abilities"] = [{"id": "mine", "name": "Soul Forge", "own": True}, {"id": "old", "name": "Old Card Power"}]
        self.s.conversations.save_state(cid, state)
        powers = [{"id": f"c{i}", "name": f"Power {i}"} for i in range(20)]  # more than the sheet holds
        self.s.scenarios.update(sc["id"], {**sc["data"], "abilities": powers})
        status, _ = await call(self.main.app, "POST", f"/api/conversations/{cid}/resources/sync", {})
        self.assertEqual(status, 200)
        names = [a["name"] for a in self.s.conversations.get_state(cid)["abilities"]]
        self.assertIn("Soul Forge", names)
        self.assertIn("Power 0", names)
        self.assertNotIn("Old Card Power", names)  # the card's own powers still follow the card


if __name__ == "__main__":
    unittest.main()
