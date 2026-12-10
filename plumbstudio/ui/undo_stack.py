"""Qt QUndoStack snapshot commands for Brief and Draft editing (Ctrl+Z / Ctrl+Y)."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Callable, Optional

from PySide6.QtGui import QUndoCommand, QUndoStack

from .._io import StaleFileError


class SnapshotUndoCommand(QUndoCommand):
    """Generic reversible snapshot command for form/editor state."""

    def __init__(
        self,
        description: str,
        before: Any,
        after: Any,
        apply_fn: Callable[[Any], None],
        current_fn: Optional[Callable[[], Any]] = None,
    ) -> None:
        super().__init__(description)
        self._before = deepcopy(before)
        self._after = deepcopy(after)
        self._apply_fn = apply_fn
        self._current_fn = current_fn
        self._first_redo = True

    def _apply(self, expected: Any, target: Any) -> None:
        if self._current_fn is not None and self._current_fn() != expected:
            # Something changed since (a revision, a schedule): restoring this snapshot
            # would silently drop that work, so the step is dropped instead.
            self.setObsolete(True)
            return
        try:
            self._apply_fn(deepcopy(target))
        except StaleFileError:  # another program changed the files: same outcome, drop the step
            self.setObsolete(True)

    def undo(self) -> None:
        self._apply(self._after, self._before)

    def redo(self) -> None:
        if self._first_redo:
            self._first_redo = False
            return
        self._apply(self._before, self._after)


def push_snapshot(
    stack: QUndoStack,
    description: str,
    before: Any,
    after: Any,
    apply_fn: Callable[[Any], None],
    current_fn: Optional[Callable[[], Any]] = None,
) -> bool:
    """Push a SnapshotUndoCommand onto ``stack`` if ``before != after``.

    With ``current_fn``, undo/redo only apply while the live state still equals the
    state the step left behind; otherwise the step is dropped from the stack.
    """
    if before == after:
        return False
    stack.push(SnapshotUndoCommand(description, before, after, apply_fn, current_fn))
    return True
