"""Online services (Groq, OpenRouter) as AI engines: address, key, model and request shape."""
import asyncio
import unittest

from app.config import SECRET_MASK, embedding_key
from app.llm import LLMClient, LLMError

from tests.test_core import make_services

BASE = {"temperature": 0.8, "top_p": 0.9, "max_tokens": 500, "top_k": 40, "min_p": 0.05, "repeat_penalty": 1.1,
        "llm_base_url": "http://localhost:1234/v1", "api_key": "lm-studio", "model": "local-model",
        "groq_api_key": "gk", "groq_model": "llama-x", "openrouter_api_key": "ok", "openrouter_model": ""}


class ProviderTests(unittest.TestCase):
    def client(self, engine):
        return LLMClient(lambda: dict(BASE, ai_engine=engine))

    def test_each_service_has_its_own_address_and_key(self):
        groq, router, lm = self.client("groq"), self.client("openrouter"), self.client("lmstudio")
        self.assertEqual(groq._base(), "https://api.groq.com/openai/v1")
        self.assertEqual(router._base(), "https://openrouter.ai/api/v1")
        self.assertEqual(groq._headers()["Authorization"], "Bearer gk")
        self.assertEqual(router._headers()["Authorization"], "Bearer ok")
        self.assertEqual(lm._base(), "http://localhost:1234/v1")
        self.assertEqual(lm._headers()["Authorization"], "Bearer lm-studio")

    def test_the_model_must_be_picked_for_an_online_service(self):
        self.assertEqual(asyncio.run(self.client("groq")._resolve_model()), "llama-x")
        with self.assertRaises(LLMError):
            asyncio.run(self.client("openrouter")._resolve_model())

    def test_online_services_do_not_get_llamacpp_only_knobs(self):
        p = self.client("groq")._payload([], "m", True, None, {"story": True})
        for key in ("top_k", "min_p", "repeat_penalty", "id_slot", "cache_prompt"):
            self.assertNotIn(key, p)
        lm = self.client("lmstudio")._payload([], "m", True, None, {})
        self.assertEqual((lm["top_k"], lm["min_p"], lm["repeat_penalty"]), (40, 0.05, 1.1))

    def test_online_services_take_at_most_four_stop_words(self):
        from app.engine import stop_words
        words = stop_words("Aster")
        self.assertGreater(len(words), 4)
        self.assertEqual(len(self.client("groq")._payload([], "m", True, words, {})["stop"]), 4)
        self.assertNotIn("\nUser:", self.client("groq")._payload([], "m", True, words, {})["stop"])
        self.assertEqual(self.client("lmstudio")._payload([], "m", True, words, {})["stop"], words)

    def test_no_embeddings_online(self):
        self.assertEqual(embedding_key({"ai_engine": "groq", "embedding_model": "x"}), "")
        self.assertEqual(embedding_key({"ai_engine": "lmstudio", "embedding_model": "x"}), "x")


class ProviderSettingsTests(unittest.TestCase):
    def test_engine_values_and_secret_keys(self):
        s = make_services()
        for engine in ("groq", "openrouter", "builtin", "lmstudio"):
            s.settings.update({"ai_engine": engine})
        with self.assertRaises(ValueError):
            s.settings.update({"ai_engine": "ollama"})
        s.settings.update({"groq_api_key": "secret-1", "openrouter_api_key": "secret-2"})
        public = s.settings.public()
        self.assertEqual((public["groq_api_key"], public["openrouter_api_key"]), (SECRET_MASK, SECRET_MASK))
        s.settings.update({"groq_api_key": SECRET_MASK})  # saving the dots keeps the key
        self.assertEqual(s.settings.get("groq_api_key"), "secret-1")




class WindowTests(unittest.TestCase):
    def test_each_engine_keeps_its_own_window(self):
        s = make_services()
        s.settings.update({"ai_engine": "builtin", "window_builtin": 8192})
        s.settings.update({"ai_engine": "groq"})
        self.assertEqual(s.settings.get("context_window"), 5632)      # Groq's own default
        s.settings.update({"window_groq": 4096})
        self.assertEqual(s.settings.get("context_window"), 4096)
        s.settings.update({"ai_engine": "builtin"})
        self.assertEqual(s.settings.get("context_window"), 8192)      # the local window came back untouched
        s.settings.update({"ai_engine": "groq"})
        self.assertEqual(s.settings.get("context_window"), 4096)

    def test_a_window_typed_the_old_way_belongs_to_the_engine_in_use(self):
        s = make_services()
        s.settings.update({"ai_engine": "groq"})
        s.settings.update({"context_window": 6000})
        self.assertEqual((s.settings.get("window_groq"), s.settings.get("window_builtin")), (6000, 8192))

    def test_the_suggested_window_fits_one_minute(self):
        from app.providerlimits import limits_for, suggested_window
        self.assertEqual(suggested_window(8000), 5632)
        self.assertIsNone(suggested_window(None))
        self.assertEqual(limits_for("groq")["models"][0]["suggested_window"], 5632)
        self.assertIsNone(limits_for("nope"))
if __name__ == "__main__":
    unittest.main()


class RateLimitTests(unittest.TestCase):
    TPM = ('{"error":{"message":"Rate limit reached for model on tokens per minute (TPM): Limit 8000, Used 7000, '
           'Requested 3000. Please try again in 2.5s.","type":"tokens","code":"rate_limit_exceeded"}}')
    DAY = ('{"error":{"message":"Rate limit reached on tokens per day (TPD): Limit 200000. '
           'Please try again in 21m17.28s.","type":"tokens"}}')
    BIG = ('{"error":{"message":"Request too large on input tokens per minute (ITPM): Limit 7000, Requested 7128",'
           '"type":"tokens","code":"rate_limit_exceeded"}}')

    def test_a_short_wait_is_waited_out(self):
        from app.llm import rate_problem
        kind, seconds = rate_problem(429, self.TPM)
        self.assertEqual(kind, "wait")
        self.assertAlmostEqual(seconds, 3.0)
        self.assertEqual(rate_problem(429, "slow down", {"retry-after": "7"})[1], 7.5)

    def test_a_daily_limit_is_not_waited_out(self):
        from app.llm import rate_problem
        kind, seconds = rate_problem(429, self.DAY)
        self.assertEqual(kind, "day")
        self.assertAlmostEqual(seconds, 21 * 60 + 17.78, places=1)

    def test_a_prompt_bigger_than_the_minute_allowance_is_named(self):
        from app.llm import rate_problem
        self.assertEqual(rate_problem(413, self.BIG), ("big", 7000, 7128))
        self.assertIsNone(rate_problem(500, self.TPM))
        self.assertIsNone(rate_problem(400, "bad request"))

    def test_the_messages_tell_what_to_do(self):
        c = LLMClient(lambda: dict(BASE, ai_engine="groq"))
        self.assertIn("Lower the context window", str(c._limit_error(("big", 7000, 7128))))
        self.assertIn("21 min", str(c._limit_error(("day", 1277.8))))

    def test_the_stream_waits_and_tells_the_screen(self):
        import httpx
        from app import llm as llm_module
        calls = []

        def handler(request):
            calls.append(1)
            if len(calls) == 1:
                return httpx.Response(429, text=self.TPM)
            return httpx.Response(200, text='data: {"choices":[{"delta":{"content":"Hi"}}]}\n\ndata: [DONE]\n\n')

        async def run():
            c = LLMClient(lambda: dict(BASE, ai_engine="groq"))
            c._client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
            slept = []
            real = llm_module.asyncio.sleep

            async def fake(seconds):
                slept.append(seconds)
            llm_module.asyncio.sleep = fake
            try:
                return [x async for x in c.stream_chat([{"role": "user", "content": "x"}])], slept
            finally:
                llm_module.asyncio.sleep = real

        out, slept = asyncio.run(run())
        self.assertEqual(out[0], {"wait": 3, "service": "Groq"})
        self.assertEqual(out[1:], ["Hi"])
        self.assertEqual(len(slept), 1)
