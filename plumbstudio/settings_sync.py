"""Shared PlumbCenter settings sync (~/.plumbnote/settings.json).

Reads and writes shared UI preferences (such as dark/light theme) while
preserving any unrelated keys managed by PlumbCenter or sibling apps.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

VALID_THEMES = ("dark", "light")


def default_settings_path() -> Path:
    """Return the shared PlumbCenter settings.json path."""
    return Path.home() / ".plumbnote" / "settings.json"


def load_shared_settings(path: Optional[str | Path] = None) -> Dict[str, Any]:
    """Load ~/.plumbnote/settings.json safely, returning {} if missing or invalid."""
    target = Path(path) if path is not None else default_settings_path()
    if not target.exists():
        return {}
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def load_shared_theme(path: Optional[str | Path] = None) -> Optional[str]:
    """Return 'dark' or 'light' from shared settings, or None if unset/invalid."""
    data = load_shared_settings(path)
    raw = data.get("theme")
    if isinstance(raw, str):
        normalized = raw.strip().lower()
        if normalized in VALID_THEMES:
            return normalized
    return None


def save_shared_theme(theme: str, path: Optional[str | Path] = None) -> Path:
    """Persist 'theme' into ~/.plumbnote/settings.json while preserving other keys."""
    normalized = theme.strip().lower()
    if normalized not in VALID_THEMES:
        raise ValueError(f"Unsupported theme {theme!r}; expected one of {VALID_THEMES}")

    target = Path(path) if path is not None else default_settings_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    data = load_shared_settings(target)
    data["theme"] = normalized
    payload = json.dumps(data, indent=2) + "\n"
    tmp = target.with_suffix(target.suffix + ".tmp")
    tmp.write_text(payload, encoding="utf-8")
    try:
        tmp.replace(target)
    except PermissionError:
        # Windows QFileSystemWatcher or AV scanners can briefly lock target against os.replace
        target.write_text(payload, encoding="utf-8")
        try:
            tmp.unlink()
        except OSError:
            pass
    return target
