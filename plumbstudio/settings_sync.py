"""Shared Plumbnote settings sync (<PLUMBNOTE_HOME or ~/.plumbnote>/settings.json).

Reads and writes shared UI preferences (such as dark/light theme) while
preserving any unrelated keys managed by PlumbCenter or sibling apps.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from plumbnote_common import settings as shared_settings
from plumbnote_common.paths import settings_path

VALID_THEMES = ("dark", "light", "system")  # "system" follows the OS (plumbnote-common 0.2)


def default_settings_path() -> Path:
    """Return the shared settings.json: $PLUMBNOTE_HOME/settings.json, else ~/.plumbnote/settings.json."""
    return settings_path()


def load_shared_settings(path: Optional[str | Path] = None) -> Dict[str, Any]:
    """Load the shared settings safely for reading, returning {} if missing or unreadable."""
    return shared_settings.read_settings(path=path)


def load_shared_theme(path: Optional[str | Path] = None) -> Optional[str]:
    """Return 'dark', 'light' or 'system' from shared settings, or None if unset/invalid."""
    return shared_settings.load_theme(path=path, themes=VALID_THEMES)


def save_shared_theme(theme: str, path: Optional[str | Path] = None) -> Path:
    """Merge 'theme' into the shared settings.json, keeping every other key.

    If the existing file cannot be read (locked, damaged), nothing is written and
    ValueError is raised: overwriting it would erase the other apps' settings.
    """
    # PlumbCenter's settings.json contract carries "version"; add it only when missing.
    extra = None if "version" in load_shared_settings(path) else {"version": 1}
    return shared_settings.save_theme(theme, path=path, themes=VALID_THEMES, extra=extra)
