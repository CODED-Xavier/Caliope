"""Paths and user-editable settings (stored in the database, editable from the UI)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from .db import Database

# Two ways to run: from the source folder (Play.bat), or as the Windows program (Caliope.exe, built by
# build-exe.bat). The program keeps its read-only parts inside its _internal folder and your saves next to it.
FROZEN = bool(getattr(sys, "frozen", False))
if FROZEN:
    APP_HOME = Path(sys.executable).resolve().parent         # the folder that holds Caliope.exe
    _BUNDLE = Path(getattr(sys, "_MEIPASS", APP_HOME))
    BASE_DIR = APP_HOME
    SEED_DIR = _BUNDLE / "app" / "seed"
    FRONTEND_DIST = _BUNDLE / "frontend_dist"
else:
    BASE_DIR = Path(__file__).resolve().parent.parent       # the backend/ folder
    APP_HOME = BASE_DIR.parent                              # the project folder
    SEED_DIR = Path(__file__).resolve().parent / "seed"
    FRONTEND_DIST = APP_HOME / "frontend" / "dist"
APP_VERSION = "3.31.0"
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "rpg.db"
SKILLS_DIR = BASE_DIR / "skills"

DEFAULT_SETTINGS: dict = {
    # --- Connection to the local model server (LM Studio by default) ---
    "llm_base_url": "http://localhost:1234/v1",
    "api_key": "lm-studio",
    "model": "",              # blank = first model the server reports
    "embedding_model": "",    # blank = no embeddings (keyword memory search only)
    # --- Generation ---
    "temperature": 0.85,
    "top_p": 0.95,
    "top_k": 40,
    "min_p": 0.05,
    "repeat_penalty": 1.08,
    "dry_multiplier": 0.0,        # built-in engine, story replies only: punishes repeated phrases (0 = off, try 0.8)
    "max_tokens": 800,            # hard cap for one reply (the "Reply length" setting is usually lower)
    "reply_length": "medium",     # short | medium | long
    "window_builtin": 8192,       # the context window of each engine; "context_window" below is the one in use now
    "window_groq": 5632,          # Groq's free tier reads 8K tokens a minute: a smaller window fits one turn in it
    "window_openrouter": 8192,
    "window_lmstudio": 8192,
    "context_window": 8192,   # must match the context length loaded in LM Studio (the built-in engine uses it directly)
    # --- AI engine: LM Studio (default) or the built-in llama.cpp engine ---
    "ai_engine": "builtin",       # builtin (no LM Studio needed) | groq | openrouter | lmstudio (any other server)
    "groq_api_key": "",           # online services: the key and the chat model of each (blank model = ask the user to pick)
    "groq_model": "",
    "openrouter_api_key": "",
    "openrouter_model": "",
    "engine_model_path": "",      # .gguf file for the story model
    "model_folders": "",          # extra folders with .gguf models (one per line), added in the Models window
    "engine_embedding_path": "",  # optional .gguf embedding model (memory search by meaning)
    "engine_port": 8091,
    "engine_gpu_layers": "auto",  # auto | all | a number (lower it when video memory runs out)
    "engine_keep_prefix": True,   # save each game's already-read beginning to disk (a cold start in seconds)
    # --- Behaviour ---
    "response_language": "en",     # "en", "pt-BR" or "auto"
    "ui_language": "en",           # the interface: "en" or "pt-BR"
    "extra_instructions": "",      # appended to every system prompt
    "state_tracking": True,        # extra model call after each turn to update HP/gold/relationships/memories
    "tracker_skip": True,          # skip that call on quiet turns (pure talk); it reads them later
    "relationship_max_step": 20,   # max relationship change per turn
    "tracker_by_code": True,       # attitudes, promises and memories read by code, not by a second AI call
    "scene_director": True,        # the app keeps who is in the scene and tells the model (app/scene.py)
    # --- Memory ---
    "auto_summary": True,
    "recent_rounds": 10,          # rounds (player message + reply) kept word for word
    "fold_block_rounds": 5,       # when full, this many of the oldest rounds are folded into the summary at once
    "pinned_memory_limit": 2000,  # characters in the "remember this" box
    "summary_char_budget": 1500,
    "memory_top_k": 5,
    "memory_char_budget": 900,    # characters of recalled facts added to each turn
    "memory_min_similarity": 0.40,
    "show_timing": True,
    "chars_per_token": 3.4,
    "continue_last": False,       # start in the last game played instead of the main menu

    "app_window": True,           # Play.bat / Caliope.exe open the game in its own window instead of a browser tab       # measured automatically from the model server's real token counts
    # --- Cards and skills ---
    "default_card_kind": "roleplay",  # type used for new cards: roleplay | adventure
    "skills_char_budget": 3500,       # max characters of attached skill text shared by one card's skills
    # --- Rulebooks ---
    "rules_char_budget": 1400,        # characters of rulebook passages added to a turn (about 350 tokens)
    # --- Scene pictures (optional, uses the free Pollinations.ai service over the internet) ---
    "scene_pictures": False,
    "voice_name": "",             # narration voice (Piper), e.g. en_US-lessac-medium; empty = off
    "voice_speed": 1.0,
    "voice_auto": False,          # read every new reply aloud
    "tutorial_done": False,       # the first-run tour was shown (or skipped)
    "backups": True,              # a copy of all games every day in data/backups
    "backups_keep": 7,
    "auto_keep_pictures": True,   # the first scene picture of each place goes in the map bag
    "picture_service": "pollinations",  # pollinations (free, no account) | pixai (your own API key)
    "pixai_api_key": "",
    "pixai_model": "",            # PixAI model version ID
    # --- Cloudflare R2 (optional private cloud storage for card pictures) ---
    "r2_account_id": "",
    "r2_bucket": "",
    "r2_access_key_id": "",
    "r2_secret_access_key": "",
    "scene_picture_style": "atmospheric fantasy painting, detailed, cinematic lighting",
}


# Saved keys are never sent back to the screen: it gets these dots, and saving the dots keeps the key.
SECRET_SETTINGS = ("api_key", "groq_api_key", "openrouter_api_key", "pixai_api_key", "r2_access_key_id", "r2_secret_access_key")
SECRET_MASK = "•" * 8

# Online services with an OpenAI-style API: where they live and which settings hold their key and chat model
PROVIDERS = {
    "groq": {"label": "Groq", "base": "https://api.groq.com/openai/v1", "key": "groq_api_key", "model": "groq_model"},
    "openrouter": {"label": "OpenRouter", "base": "https://openrouter.ai/api/v1", "key": "openrouter_api_key",
                   "model": "openrouter_model"},
}


def embedding_key(settings: dict) -> str:
    """Name of the embedding model in use ('' = none). Stored vectors are tagged with it, so a different model
    re-embeds instead of mixing incompatible vectors."""
    if settings.get("ai_engine") == "builtin":
        path = settings.get("engine_embedding_path") or ""
        return "gguf:" + Path(path).stem if path else ""
    if settings.get("ai_engine") in PROVIDERS:
        return ""  # these services give no embedding model: memory search by keywords only
    return settings.get("embedding_model") or ""


# numbers outside these are pulled back in: a 0 or a negative one breaks the prompt or the model call
LIMITS = {"temperature": (0, 2), "top_p": (0, 1), "top_k": (0, 1000), "min_p": (0, 1), "repeat_penalty": (0.5, 2), "dry_multiplier": (0, 2),
          "max_tokens": (64, 4096), "context_window": (1024, 131072), "window_builtin": (1024, 131072),
          "window_groq": (1024, 131072), "window_openrouter": (1024, 131072), "window_lmstudio": (1024, 131072), "relationship_max_step": (0, 100),
          "recent_rounds": (1, 100), "fold_block_rounds": (1, 50), "pinned_memory_limit": (0, 20000),
          "summary_char_budget": (200, 20000), "memory_top_k": (0, 50), "memory_char_budget": (0, 20000),
          "memory_min_similarity": (0, 1), "chars_per_token": (2.5, 5), "backups_keep": (1, 365),
          "skills_char_budget": (0, 40000), "rules_char_budget": (0, 20000), "voice_speed": (0.25, 3)}


class SettingsStore:
    """Defaults merged with whatever the user saved."""

    def __init__(self, db: Database):
        self.db = db
        self._cache: dict | None = None

    def all(self) -> dict:
        if self._cache is None:
            merged = dict(DEFAULT_SETTINGS)
            saved = set()
            for row in self.db.query("SELECT key, value FROM settings"):
                saved.add(row["key"])
                if row["key"] in DEFAULT_SETTINGS:
                    try:
                        merged[row["key"]] = self._coerce(row["key"], json.loads(row["value"]))
                    except (ValueError, TypeError):
                        pass
            if "window_builtin" not in saved and merged["ai_engine"] == "builtin":
                merged["window_builtin"] = merged["context_window"]  # a game saved before each engine had its own window
            merged["context_window"] = merged["window_" + merged["ai_engine"]]  # the window of the engine in use
            self._cache = merged
        return dict(self._cache)

    def public(self, values: dict | None = None) -> dict:
        """The settings as the screen may see them."""
        values = dict(values if values is not None else self.all())
        for key in SECRET_SETTINGS:
            if values.get(key):
                values[key] = SECRET_MASK
        return values

    def get(self, key: str):
        return self.all()[key]

    def update(self, values: dict) -> dict:
        before = self.all()
        with self.db.transaction():
            for key, value in values.items():
                if key not in DEFAULT_SETTINGS:
                    raise ValueError(f"Unknown setting: {key}")
                if key in SECRET_SETTINGS and value == SECRET_MASK:
                    continue
                coerced = self._coerce(key, value)
                self.db.execute(
                    "INSERT INTO settings(key, value) VALUES(?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (key, json.dumps(coerced)),
                )
        self._cache = None
        after = self.all()
        slot = "window_" + after["ai_engine"]
        typed = self._coerce("context_window", values["context_window"]) if "context_window" in values else None
        if slot not in values and typed is not None and typed != before["context_window"]:
            # the window typed for the engine in use (older callers): it belongs to that engine
            self.db.execute("INSERT INTO settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                            (slot, json.dumps(typed)))
            self._cache = None
            after = self.all()
        return after

    @staticmethod
    def _coerce(key: str, value):
        default = DEFAULT_SETTINGS[key]
        if key == "picture_service" and value not in ("pollinations", "pixai"):
            raise ValueError("picture_service must be 'pollinations' or 'pixai'")
        if key == "ui_language" and value not in ("en", "pt-BR"):
            raise ValueError("ui_language must be 'en' or 'pt-BR'")
        if key == "ai_engine" and value not in ("lmstudio", "builtin", *PROVIDERS):
            raise ValueError("ai_engine must be 'builtin', 'groq', 'openrouter' or 'lmstudio'")
        if key == "engine_gpu_layers":
            value = str(value).strip().lower() or "auto"
            if value not in ("auto", "all") and not value.isdigit():
                raise ValueError("GPU layers must be auto, all or a number")
            return value
        if key == "engine_port" and not 1024 <= int(value) <= 65000:
            raise ValueError("The engine port must be between 1024 and 65000")
        if isinstance(default, bool):
            if isinstance(value, str):
                return value.strip().lower() in ("1", "true", "yes", "on")
            return bool(value)
        if isinstance(default, (int, float)):
            number = type(default)(value)
            low, high = LIMITS.get(key, (number, number))
            return type(default)(min(high, max(low, number)))
        return "" if value is None else str(value)
