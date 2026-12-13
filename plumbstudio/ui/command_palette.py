"""Command Palette dialog (Ctrl+K) for quick keyboard navigation and actions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, List, Optional, Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)


@dataclass
class PaletteCommand:
    """A single executable command shown in the Command Palette."""

    id: str
    title: str
    subtitle: str
    callback: Callable[[], None]
    shortcut: str = ""


class CommandPaletteDialog(QDialog):
    """Filterable keyboard-first Command Palette (Ctrl+K)."""

    def __init__(
        self,
        commands: Sequence[PaletteCommand],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._commands: List[PaletteCommand] = list(commands)
        self._filtered: List[PaletteCommand] = []

        self.setWindowTitle("Command Palette")
        self.setObjectName("commandPaletteDialog")
        self.setAccessibleName("Command Palette")
        self.setAccessibleDescription(
            "Type to filter PlumbStudio actions and press Enter to run."
        )
        self.setModal(True)
        self.resize(760, 420)

        self.search_input = QLineEdit()
        self.search_input.setObjectName("commandPaletteSearch")
        self.search_input.setAccessibleName("Filter commands")
        self.search_input.setPlaceholderText("Type a command… (e.g. Export, Theme, Settings)")

        self.command_list = QListWidget()
        self.command_list.setObjectName("commandPaletteList")
        self.command_list.setAccessibleName("Matching commands")

        hint = QLabel("Enter to run · ↑/↓ to navigate · Esc to close")
        hint.setProperty("role", "muted")

        layout = QVBoxLayout(self)
        layout.addWidget(self.search_input)
        layout.addWidget(self.command_list, stretch=1)
        layout.addWidget(hint)

        self.search_input.textChanged.connect(self.filter_commands)
        self.search_input.returnPressed.connect(self.run_selected)
        self.command_list.itemActivated.connect(lambda _item: self.run_selected())

        self.filter_commands("")
        self.search_input.setFocus()

    def filter_commands(self, query: str) -> int:
        """Filter visible commands by case-insensitive substring match."""
        needle = query.strip().lower()
        self._filtered = [
            cmd
            for cmd in self._commands
            if not needle
            or needle in cmd.title.lower()
            or needle in cmd.subtitle.lower()
            or needle in cmd.id.lower()
        ]
        self.command_list.clear()
        for cmd in self._filtered:
            shortcut_part = f"  [{cmd.shortcut}]" if cmd.shortcut else ""
            label = f"{cmd.title}{shortcut_part} — {cmd.subtitle}"
            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, cmd.id)
            self.command_list.addItem(item)
        if self._filtered:
            self.command_list.setCurrentRow(0)
        return len(self._filtered)

    def run_selected(self) -> bool:
        """Execute the currently highlighted command and close the palette."""
        row = self.command_list.currentRow()
        if row < 0 or row >= len(self._filtered):
            return False
        cmd = self._filtered[row]
        self.accept()
        cmd.callback()
        return True

    def keyPressEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        if event.key() == Qt.Key_Down and self.command_list.count() > 0:
            next_row = min(
                self.command_list.currentRow() + 1, self.command_list.count() - 1
            )
            self.command_list.setCurrentRow(next_row)
            return
        if event.key() == Qt.Key_Up and self.command_list.count() > 0:
            prev_row = max(self.command_list.currentRow() - 1, 0)
            self.command_list.setCurrentRow(prev_row)
            return
        super().keyPressEvent(event)
