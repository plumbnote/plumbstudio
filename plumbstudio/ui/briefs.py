"""UI-side access to the briefs saved with a workspace."""

from __future__ import annotations

from typing import Optional

from plumbstudio.brief_store import BriefStore
from plumbstudio.models import Brief
from plumbstudio.queue import EditorialQueue

# What BriefStore raises for unreadable or malformed files.
STORE_ERRORS = (OSError, ValueError, TypeError, KeyError, AttributeError)


def open_brief_store(queue: EditorialQueue) -> BriefStore:
    """Return the brief store that belongs to the queue's workspace.

    BriefStore appends ``.plumbstudio`` itself, so a workspace already inside
    that folder is rooted one level up.
    """
    folder = queue.workspace_path.parent
    if folder.name == ".plumbstudio":
        folder = folder.parent
    return BriefStore(folder)


def find_brief(queue: EditorialQueue, brief_id: str) -> Optional[Brief]:
    """Return the saved brief, or None when it is missing or unreadable."""
    try:
        return open_brief_store(queue).load_brief(brief_id)
    except STORE_ERRORS:
        return None
