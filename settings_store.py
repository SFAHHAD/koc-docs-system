"""User settings - controlled from web UI only. Stored in data/user_settings.json"""
import json
from pathlib import Path
from config import DATA_DIR

SETTINGS_PATH = DATA_DIR / "user_settings.json"

_DEFAULTS = {
    "gemini_api_key": "",
    "gemini_model": "gemini-2.5-flash",
}

_VALID_MODELS = {"gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.5-pro", "gemini-3-flash-preview", "gemini-3.1-pro-preview"}


def _normalize_model(s: str) -> str:
    """Normalize model string (e.g. unicode hyphens) and return exact match from _VALID_MODELS or default."""
    if not s:
        return _DEFAULTS["gemini_model"]
    s = str(s).strip().replace("\u2010", "-").replace("\u2011", "-").replace("\u2012", "-").replace("\u2013", "-").replace("\u2014", "-").replace("\u2212", "-")
    return s if s in _VALID_MODELS else _DEFAULTS["gemini_model"]


def get_user_settings():
    """Read user settings (does not touch config.yaml). Always returns valid gemini_model."""
    try:
        if SETTINGS_PATH.exists():
            with open(SETTINGS_PATH, encoding="utf-8") as f:
                data = json.load(f)
                data = data or {}
                out = {**_DEFAULTS, **data}
                out["gemini_model"] = _normalize_model(out.get("gemini_model") or "")
                return out
    except Exception:
        pass
    return dict(_DEFAULTS)


def save_user_settings(updates: dict):
    """Save user settings (writes only to data/user_settings.json)"""
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    current = get_user_settings()
    allowed = {"gemini_api_key", "gemini_model"}
    for k, v in updates.items():
        if k not in allowed:
            continue
        if k == "gemini_model":
            v = _normalize_model(v)
        current[k] = v
    with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
        json.dump(current, f, indent=2, ensure_ascii=False)
        f.flush()
    return current
