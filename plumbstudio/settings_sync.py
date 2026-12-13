"""Shared Plumbnote settings sync (<PLUMBNOTE_HOME or ~/.plumbnote>/settings.json).

Reads and writes shared UI preferences (such as dark/light theme) while
preserving any unrelated keys managed by PlumbCenter or sibling apps.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, Optional

from ._io import write_json_atomic

VALID_THEMES = ("dark", "light", "system")  # "system" follows the OS (plumbnote-common 0.2)


def default_settings_path() -> Path:
    """Return the shared settings.json: $PLUMBNOTE_HOME/settings.json, else ~/.plumbnote/settings.json."""
    home = os.environ.get("PLUMBNOTE_HOME")
    return (Path(home).expanduser() if home else Path.home() / ".plumbnote") / "settings.json"


def _read(target: Path) -> Dict[str, Any]:
    """The settings dict; {} if the file is missing. Raises ValueError if it cannot be read."""
    if not target.exists():
        return {}
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:  # ValueError covers bad JSON and bad UTF-8
        raise ValueError(f"Could not read shared settings {target}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Shared settings {target} is not a JSON object")
    return data


def load_shared_settings(path: Optional[str | Path] = None) -> Dict[str, Any]:
    """Load the shared settings safely for reading, returning {} if missing or unreadable."""
    try:
        return _read(Path(path) if path is not None else default_settings_path())
    except ValueError:
        return {}


def load_shared_theme(path: Optional[str | Path] = None) -> Optional[str]:
    """Return 'dark', 'light' or 'system' from shared settings, or None if unset/invalid."""
    data = load_shared_settings(path)
    raw = data.get("theme")
    if isinstance(raw, str):
        normalized = raw.strip().lower()
        if normalized in VALID_THEMES:
            return normalized
    return None


def save_shared_theme(theme: str, path: Optional[str | Path] = None) -> Path:
    """Merge 'theme' into the shared settings.json, keeping every other key.

    If the existing file cannot be read (locked, damaged), nothing is written and
    ValueError is raised: overwriting it would erase the other apps' settings.
    """
    normalized = theme.strip().lower()
    if normalized not in VALID_THEMES:
        raise ValueError(f"Unsupported theme {theme!r}; expected one of {VALID_THEMES}")

    target = Path(path) if path is not None else default_settings_path()
    data = _read(target)
    data.setdefault("version", 1)  # PlumbCenter's settings.json contract
    data["theme"] = normalized
    write_json_atomic(target, data)
    return target
