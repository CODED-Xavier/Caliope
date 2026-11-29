"""Audit stage 2, security: saved keys stay on the server, port 3000, skill downloads and replacing a skill."""
import importlib.util
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from app import skills
from app.config import SECRET_MASK
from app.images import ImageError
from tests.test_core import make_services

HAS_WEB = importlib.util.find_spec("fastapi") is not None
SECRETS = ("api_key", "pixai_api_key", "r2_access_key_id", "r2_secret_access_key")


def zip_of(name: str, body: str = "Do it well.") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(f"{name}/SKILL.md", f"---\nname: {name}\ndescription: test\n---\n{body}\n")
    return buf.getvalue()


class SecretSettingTests(unittest.TestCase):
    def test_keys_are_masked_and_the_mask_keeps_them(self):
        s = make_services()
        s.settings.update({k: f"secret-{k}" for k in SECRETS})
        shown = s.settings.public()
        for k in SECRETS:
            self.assertEqual(shown[k], SECRET_MASK)
        s.settings.update(shown)  # the Settings window saves everything it was given
        self.assertEqual({k: s.settings.get(k) for k in SECRETS}, {k: f"secret-{k}" for k in SECRETS})
        s.settings.update({"pixai_api_key": "", "api_key": "new"})
        self.assertEqual((s.settings.get("pixai_api_key"), s.settings.get("api_key")), ("", "new"))
        self.assertEqual(s.settings.public()["pixai_api_key"], "")


@unittest.skipUnless(HAS_WEB, "FastAPI is not installed here")
class SafetyApiTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        from app import main
        self.main = main
        main.app.state.svc = self.s = make_services()
        main.app.state.tasks = set()

    async def call(self, *args, **kw):
        from tests.test_api_smoke import call
        return await call(self.main.app, *args, **kw)

    async def test_keys_never_leave_and_port_3000_is_gone(self):
        self.s.settings.update({"pixai_api_key": "very-secret"})
        for method, body in (("GET", None), ("PUT", {"pixai_api_key": SECRET_MASK})):
            status, out = await self.call(method, "/api/settings", body)
            self.assertEqual((status, out["pixai_api_key"]), (200, SECRET_MASK))
        self.assertEqual(self.s.settings.get("pixai_api_key"), "very-secret")
        origins = next(m for m in self.main.app.user_middleware if "allow_origins" in m.kwargs).kwargs["allow_origins"]
        self.assertFalse([o for o in origins if o.endswith(":3000")])

    async def test_replacing_a_skill_asks_first(self):
        folder = Path(tempfile.mkdtemp()) / "x.zip"
        folder.write_bytes(zip_of("magic-rules"))
        status, _ = await self.call("POST", "/api/skills/install", {"source": str(folder)})
        self.assertEqual(status, 200)
        status, out = await self.call("POST", "/api/skills/install", {"source": str(folder)})
        self.assertEqual((status, out["confirm"]), (409, "replace_skill"))
        self.assertIn("magic-rules", out["detail"])
        status, _ = await self.call("POST", "/api/skills/install", {"source": str(folder), "replace": True})
        self.assertEqual(status, 200)


class ReplaceSkillTests(unittest.TestCase):
    def test_nothing_is_replaced_without_a_yes(self):
        s = make_services()
        s.skills.install_from_zip_bytes(zip_of("magic-rules", "old words"))
        with self.assertRaises(skills.SkillExists):
            s.skills.install_from_zip_bytes(zip_of("magic-rules", "new words"))
        installed = s.skills.dir / "magic-rules" / "SKILL.md"
        self.assertIn("old words", installed.read_text(encoding="utf-8"))
        s.skills.install_from_zip_bytes(zip_of("magic-rules", "new words"), replace=True)
        self.assertIn("new words", installed.read_text(encoding="utf-8"))


class SkillDownloadTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        import httpx
        self.httpx = httpx
        self.s = make_services()
        self.asked: list[str] = []

    def serve(self, handler):
        def record(request):
            self.asked.append(str(request.url))
            return handler(request)
        return self.httpx.MockTransport(record)

    def only_public(self, url):
        if "127.0.0.1" in url:
            raise ImageError("Links that point inside your own network are not allowed.")
        return url

    async def install(self, handler):
        with mock.patch.object(skills, "validate_url", self.only_public):
            return await self.s.skills.install_from_url("https://example.com/s.zip", transport=self.serve(handler))

    async def test_a_redirect_inside_the_network_is_refused(self):
        with self.assertRaises(skills.SkillError):
            await self.install(lambda r: self.httpx.Response(302, headers={"location": "http://127.0.0.1/x.zip"}))
        self.assertEqual(self.asked, ["https://example.com/s.zip"])

    async def test_a_public_redirect_is_followed(self):
        def handler(request):
            if request.url.path == "/s.zip":
                return self.httpx.Response(302, headers={"location": "/real.zip"})
            return self.httpx.Response(200, content=zip_of("magic-rules"))
        self.assertEqual(await self.install(handler), ["magic-rules"])

    async def test_the_download_stops_at_the_limit(self):
        sent = []

        async def endless():
            for _ in range(100):
                sent.append(1)
                yield b"x" * 1000

        with mock.patch.object(skills, "MAX_ZIP_BYTES", 5000), self.assertRaisesRegex(skills.SkillError, "too large"):
            await self.install(lambda r: self.httpx.Response(200, content=endless()))
        self.assertLess(len(sent), 20)


if __name__ == "__main__":
    unittest.main()
