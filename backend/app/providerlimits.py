"""What the free tier of each online service allows, so Settings can show it before the user picks a context window.

The numbers are copied by hand from the user's own account page and change over time: the screen says when they were
read and where to check them again. A window is suggested so that one turn (the story reply plus the tracker call)
fits in the service's tokens-per-minute limit.
"""
from __future__ import annotations

TURN_EXTRA = 2300  # tokens a turn adds to the prompt: the reply (up to ~800) and the tracker's own call (~1500)

LIMITS = {
    "groq": {
        "as_of": "2026-12-02",
        "where": "console.groq.com > Settings > Limits",
        "models": [
            {"model": "openai/gpt-oss-120b", "rpm": 30, "rpd": 1000, "tpm": 8000, "tpd": 200000},
            {"model": "openai/gpt-oss-20b", "rpm": 30, "rpd": 1000, "tpm": 8000, "tpd": 200000},
            {"model": "qwen/qwen3.8-27b", "rpm": 30, "rpd": 1000, "tpm": 8000, "tpd": 200000},
            {"model": "allam-2-7b", "rpm": 30, "rpd": 7000, "tpm": 6000, "tpd": 500000},
            {"model": "openai/gpt-oss-safeguard-20b", "rpm": 3, "rpd": 1000, "tpm": 2000, "tpd": 200000},
        ],
    },
    "openrouter": {
        "as_of": "2026-12-02",
        "where": "openrouter.ai > Settings > Limits (approximate: free models end in :free)",
        "models": [
            {"model": "(free models, :free)", "rpm": 20, "rpd": 50, "tpm": None, "tpd": None},
        ],
    },
}


def suggested_window(tpm: int | None) -> int | None:
    """The biggest window (a multiple of 256) whose prompt, reply and tracker call fit in one minute's tokens."""
    if not tpm:
        return None
    return max(2048, (int(tpm) - TURN_EXTRA) // 256 * 256)


def limits_for(provider: str) -> dict | None:
    data = LIMITS.get(provider)
    if not data:
        return None
    return {**data, "models": [{**m, "suggested_window": suggested_window(m["tpm"])} for m in data["models"]]}
