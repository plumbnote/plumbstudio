"""UI-side access to the briefs saved with a workspace."""

from __future__ import annotations

from typing import Optional

from plumbstudio.brief_store import STORE_ERRORS, BriefStore, find_saved_brief, store_for_workspace
from plumbstudio.models import Brief
from plumbstudio.queue import EditorialQueue

__all__ = ["STORE_ERRORS", "open_brief_store", "find_brief"]


def open_brief_store(queue: EditorialQueue) -> BriefStore:
    return store_for_workspace(queue.workspace_path)


def find_brief(queue: EditorialQueue, brief_id: str) -> Optional[Brief]:
    return find_saved_brief(queue.workspace_path, brief_id)
