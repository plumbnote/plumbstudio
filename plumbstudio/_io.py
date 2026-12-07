"""Crash-safe JSON persistence shared by the workspace stores."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


def write_json_atomic(path: Path, payload: Any) -> None:
    """Write JSON next to ``path`` and swap it in, so a crash never truncates it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    try:
        os.replace(tmp, path)
    except PermissionError:
        # Windows: a watcher or AV scanner can briefly hold the target open.
        path.write_text(tmp.read_text(encoding="utf-8"), encoding="utf-8")
        tmp.unlink(missing_ok=True)


def read_json(path: Path) -> Any:
    """Read a workspace JSON file; a damaged file raises an actionable ValueError."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(
            f"{path} is damaged and cannot be read ({exc}). "
            "Restore a backup (File > Restore workspace) or move the file aside to start fresh."
        ) from exc
