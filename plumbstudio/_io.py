"""Crash-safe JSON persistence shared by the workspace stores."""

from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def write_json_atomic(path: Path, payload: Any) -> None:
    """Write JSON next to ``path`` and swap it in, so a crash never truncates it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        for attempt in range(5):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                # Windows: a watcher or AV scanner can briefly hold the target open.
                # Retry; never fall back to a plain write, which could truncate the file.
                if attempt == 4:
                    raise
                time.sleep(0.1 * (attempt + 1))
    finally:
        tmp.unlink(missing_ok=True)


class RefusedError(ValueError):
    """A workflow rule refused the action (failed check, not approved, already done); nothing changed."""


class StaleFileError(ValueError):
    """A workspace file was changed by another program since we read it; nothing was written."""


def read_json(path: Path) -> Any:
    """Read a workspace JSON file; a damaged file raises an actionable ValueError."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(
            f"{path} is damaged and cannot be read ({exc}). "
            "Restore a backup (File > Restore workspace) or move the file aside to start fresh."
        ) from exc


# Files a workspace folder holds; an export must never replace one of them.
DATA_FILE_NAMES = frozenset(
    {"workspace.json", "schedules.json", "briefs.json", "brand.json", "presets.json", "checklist.json"}
)


def refuse_data_file(path: str | Path) -> Path:
    """Return ``path`` as a Path, or raise ValueError if writing there would destroy workspace data."""
    target = Path(path)
    name = target.name.lower()  # Windows and macOS folders ignore case
    data_name = name in DATA_FILE_NAMES or name.endswith(".schedules.json")
    # A data-file name is fine in some other folder, not over a file or beside a workspace.
    live = data_name and (target.exists() or (target.parent / "workspace.json").exists())
    if not live and target.suffix.lower() == ".json" and target.is_file():
        # A custom-named workspace (e.g. campaign.json) is recognised by its content.
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = None
        live = isinstance(data, dict) and any(isinstance(data.get(k), dict) for k in ("drafts", "schedules"))
    if live:
        raise ValueError(f"Refusing to export over {target.name}, a PlumbStudio data file; choose another name.")
    return target


def utc_now_iso() -> str:
    """Current UTC time as ``YYYY-MM-DDTHH:MM:SSZ``, the one timestamp format the stores use."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def file_stamp(path: Path):
    """(mtime_ns, size) of ``path``, or None if it does not exist."""
    try:
        st = path.stat()
    except FileNotFoundError:
        return None
    return st.st_mtime_ns, st.st_size


def guard_unchanged(path: Path, stamp) -> None:
    """Refuse to save over a file another program (the CLI, a second window) changed since we read it."""
    if file_stamp(path) != stamp:
        raise StaleFileError(
            f"{path.name} was changed by another program since PlumbStudio opened it. "
            "Reload it (F5, or plumbstudio CLI: just run the command again) and redo this change, so neither copy is lost."
        )
