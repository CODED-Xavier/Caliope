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


if __name__ == "__main__":
    unittest.main()
