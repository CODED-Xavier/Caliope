"""Card types and their feature profiles.

Roleplay cards: simple and fast (characters, relationships, conversation).
Adventure cards: rules, quests and items.

A card only stores the few options the player changed in `features`; everything else comes from
the profile of its type, so changing a profile later updates every card that did not override it.
"""
from __future__ import annotations

KINDS = ("roleplay", "adventure")
TRACKERS = ("off", "lite", "full")
PANELS = ("sheet", "bag", "people", "map", "dice", "journal", "status")

PROFILES = {
    "roleplay": {
        "tracker": "lite",            # relationships, new characters, memories, place and time
        "tracker_interval": 2,        # run the tracker every N replies (it then reads all N exchanges)
        "panels": ["sheet", "people", "dice", "journal"],
        "appearance_hints": True,
        "relationships": "app",       # "app": the app's -100..+100 scale wins over any scale written in the card
        "status_by": "app",           # the card's INFO block: "app" fills it from the game state, "ai" lets the model write it
    },
    "adventure": {
        "tracker": "full",            # also HP, gold, items and quests
        "tracker_interval": 1,
        "panels": ["sheet", "bag", "people", "map", "dice", "journal"],
        "appearance_hints": True,
        "relationships": "app",
        "status_by": "app",
    },
}


def default_kind(mode: str | None) -> str:
    return "roleplay" if mode == "character" else "adventure"


def normalize_features(raw) -> dict:
    """Keep only valid overrides."""
    raw = raw if isinstance(raw, dict) else {}
    out: dict = {}
    if raw.get("tracker") in TRACKERS:
        out["tracker"] = raw["tracker"]
    try:
        interval = int(raw.get("tracker_interval"))
        if 1 <= interval <= 5:
            out["tracker_interval"] = interval
    except (TypeError, ValueError):
        pass
    if isinstance(raw.get("panels"), list):
        panels = [p for p in raw["panels"] if p in PANELS]
        if panels:
            out["panels"] = panels
    if isinstance(raw.get("appearance_hints"), bool):
        out["appearance_hints"] = raw["appearance_hints"]
    if raw.get("dice") is False:  # a card without dice: the Aedo is not told to ask for rolls
        out["dice"] = False
    if raw.get("rules_in_play") == "off":  # the text of "in fights" / "on words" rule sets is not sent (fight EXP still counts)
        out["rules_in_play"] = "off"
    if raw.get("relationships") in ("app", "card"):
        out["relationships"] = raw["relationships"]
    if raw.get("status_by") in ("app", "ai"):
        out["status_by"] = raw["status_by"]
    return out


def resolve_features(scenario: dict, settings: dict | None = None) -> dict:
    """The features a game really uses: type profile + the card's overrides + the global kill switch."""
    kind = scenario.get("kind") if scenario.get("kind") in KINDS else default_kind(scenario.get("mode"))
    features = {**PROFILES[kind], **normalize_features(scenario.get("features"))}
    if settings is not None and not settings.get("state_tracking", True):
        features["tracker"] = "off"
    features["kind"] = kind
    if str(scenario.get("sheet_template") or "").strip() and "status" not in features["panels"]:
        features["panels"] = ["status", *features["panels"]]  # a sheet picked from the library shows in the Status tab
    return features
