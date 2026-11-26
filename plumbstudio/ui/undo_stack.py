"""Qt QUndoStack snapshot commands for Brief and Draft editing (Ctrl+Z / Ctrl+Y)."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Callable

from PySide6.QtGui import QUndoCommand, QUndoStack


class SnapshotUndoCommand(QUndoCommand):
    """Generic reversible snapshot command for form/editor state."""

    def __init__(
        self,
        description: str,
        before: Any,
        after: Any,
        apply_fn: Callable[[Any], None],
    ) -> None:
        super().__init__(description)
        self._before = deepcopy(before)
        self._after = deepcopy(after)
        self._apply_fn = apply_fn
        self._first_redo = True

    def undo(self) -> None:
        self._apply_fn(deepcopy(self._before))

    def redo(self) -> None:
        if self._first_redo:
            self._first_redo = False
            return
        self._apply_fn(deepcopy(self._after))


def push_snapshot(
    stack: QUndoStack,
    description: str,
    before: Any,
    after: Any,
    apply_fn: Callable[[Any], None],
) -> bool:
    """Push a SnapshotUndoCommand onto ``stack`` if ``before != after``."""
    if before == after:
        return False
    stack.push(SnapshotUndoCommand(description, before, after, apply_fn))
    return True
