"""Customizable Pre-Publish Review Checklist widget."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from plumbstudio.checklist import ReviewChecklistStore


class PrePublishChecklistWidget(QGroupBox):
    """Interactive checklist persisted in the active workspace directory."""

    checklist_changed = Signal(bool)  # emits is_ready()

    def __init__(
        self,
        workspace_dir: str | Path,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__("Pre-publish review checklist", parent)
        self._store = ReviewChecklistStore(workspace_dir)
        self.setObjectName("prePublishChecklist")
        self.setAccessibleName("Pre-publish review checklist")

        self.summary_label = QLabel()
        self.summary_label.setObjectName("checklistSummaryLabel")

        self.items_list = QListWidget()
        self.items_list.setObjectName("checklistItemsList")
        self.items_list.setMaximumHeight(120)

        self.add_input = QLineEdit()
        self.add_input.setObjectName("checklistAddInput")
        self.add_input.setPlaceholderText("Add custom checklist item…")
        self.add_btn = QPushButton("Add")
        self.add_btn.setProperty("secondary", True)
        self.add_btn.setObjectName("checklistAddBtn")
        self.remove_btn = QPushButton("Remove Selected")
        self.remove_btn.setObjectName("secondaryButton")

        add_row = QHBoxLayout()
        add_row.addWidget(self.add_input, 1)
        add_row.addWidget(self.add_btn)
        add_row.addWidget(self.remove_btn)

        layout = QVBoxLayout(self)
        layout.addWidget(self.summary_label)
        layout.addWidget(self.items_list)
        layout.addLayout(add_row)

        self.items_list.itemChanged.connect(self._on_item_changed)
        self.add_btn.clicked.connect(lambda _c=False: self.add_custom_item())
        self.add_input.returnPressed.connect(lambda: self.add_custom_item())
        self.remove_btn.clicked.connect(lambda _c=False: self.remove_selected_item())

        self.refresh()

    @property
    def store(self) -> ReviewChecklistStore:
        return self._store

    def set_workspace_dir(self, workspace_dir: str | Path) -> None:
        self._store = ReviewChecklistStore(workspace_dir)
        self.refresh()

    def refresh(self) -> None:
        self.items_list.blockSignals(True)
        self.items_list.clear()
        for item in self._store.items:
            tag = " [required]" if item.required else " [optional]"
            lw_item = QListWidgetItem(f"{item.label}{tag}")
            lw_item.setFlags(lw_item.flags() | Qt.ItemIsUserCheckable)
            lw_item.setCheckState(Qt.Checked if item.checked else Qt.Unchecked)
            lw_item.setData(Qt.UserRole, item.item_id)
            self.items_list.addItem(lw_item)
        self.items_list.blockSignals(False)
        self.summary_label.setText(self._store.completion_summary())

    def add_custom_item(self, label: Optional[str] = None, required: bool = True) -> Optional[str]:
        text = (label if label is not None else self.add_input.text()).strip()
        if not text:
            return None
        created = self._store.add_item(text, required=required)
        if label is None:
            self.add_input.clear()
        self.refresh()
        self.checklist_changed.emit(self._store.is_ready())
        return created.item_id

    def remove_selected_item(self) -> bool:
        current = self.items_list.currentItem()
        if current is None:
            return False
        item_id = current.data(Qt.UserRole)
        removed = self._store.remove_item(str(item_id))
        if removed:
            self.refresh()
            self.checklist_changed.emit(self._store.is_ready())
        return removed

    def _on_item_changed(self, lw_item: QListWidgetItem) -> None:
        item_id = lw_item.data(Qt.UserRole)
        checked = lw_item.checkState() == Qt.Checked
        if item_id:
            self._store.toggle_item(str(item_id), checked)
            self.summary_label.setText(self._store.completion_summary())
            self.checklist_changed.emit(self._store.is_ready())
