"""Global full-text search & tag filter bar across drafts, starter templates, and presets."""

from __future__ import annotations

from typing import Callable, List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from plumbstudio.search import SearchHit, search_workspace


class GlobalSearchBar(QWidget):
    """Top-level search and tag filter bar with quick-jump result list."""

    hit_activated = Signal(str, str)  # (kind, item_id)

    def __init__(
        self,
        data_provider: Callable[[], tuple],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._data_provider = data_provider
        self._hits: List[SearchHit] = []
        self.setObjectName("globalSearchBar")
        self.setAccessibleName("Global search and tag filter")

        self.search_input = QLineEdit()
        self.search_input.setObjectName("globalSearchInput")
        self.search_input.setAccessibleName("Search drafts, templates, and presets")
        self.search_input.setPlaceholderText("Search drafts, templates, presets… (Ctrl+F)")

        self.tag_combo = QComboBox()
        self.tag_combo.setObjectName("globalSearchTagCombo")
        self.tag_combo.setAccessibleName("Filter search by tag")
        for label, value in (
            ("All tags", ""),
            ("Email", "email"),
            ("Social", "social"),
            ("LinkedIn", "linkedin"),
            ("Blog", "blog"),
            ("Awaiting review", "awaiting_review"),
            ("Changes requested", "changes_requested"),
            ("Approved", "approved"),
            ("Scheduled", "scheduled"),
            ("Delivered", "delivered"),
            ("Templates", "template"),
            ("Presets", "preset"),
        ):
            self.tag_combo.addItem(label, value)

        self.clear_btn = QPushButton("Clear")
        self.clear_btn.setObjectName("secondaryButton")

        self.results_list = QListWidget()
        self.results_list.setObjectName("globalSearchResults")
        self.results_list.setMaximumHeight(130)
        self.results_list.setVisible(False)

        row = QHBoxLayout()
        row.setContentsMargins(8, 6, 8, 4)
        row.addWidget(self.search_input, 1)
        row.addWidget(self.tag_combo)
        row.addWidget(self.clear_btn)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        layout.addLayout(row)
        layout.addWidget(self.results_list)

        self.search_input.textChanged.connect(lambda _t: self.run_search())
        self.tag_combo.currentIndexChanged.connect(lambda _i: self.run_search())
        self.clear_btn.clicked.connect(self.clear_search)
        self.results_list.itemActivated.connect(self._on_item_activated)
        self.results_list.itemClicked.connect(self._on_item_activated)

    def focus_search(self) -> None:
        self.search_input.setFocus()
        self.search_input.selectAll()

    def clear_search(self) -> None:
        self.search_input.clear()
        self.tag_combo.setCurrentIndex(0)
        self.results_list.clear()
        self.results_list.setVisible(False)
        self._hits = []

    def run_search(self) -> List[SearchHit]:
        query = self.search_input.text().strip()
        tag = str(self.tag_combo.currentData() or "")
        if not query and not tag:
            self.results_list.clear()
            self.results_list.setVisible(False)
            self._hits = []
            return []

        drafts, templates, presets = self._data_provider()
        self._hits = search_workspace(
            query, drafts=drafts, templates=templates, presets=presets, tag=tag or None
        )
        self.results_list.clear()
        for hit in self._hits:
            item = QListWidgetItem(f"{hit.title} — {hit.snippet}")
            item.setData(Qt.UserRole, (hit.kind, hit.item_id))
            self.results_list.addItem(item)
        self.results_list.setVisible(bool(self._hits))
        return list(self._hits)

    def activate_hit(self, index: int = 0) -> bool:
        if index < 0 or index >= len(self._hits):
            return False
        hit = self._hits[index]
        self.hit_activated.emit(hit.kind, hit.item_id)
        return True

    def _on_item_activated(self, item: QListWidgetItem) -> None:
        payload = item.data(Qt.UserRole)
        if isinstance(payload, tuple) and len(payload) == 2:
            self.hit_activated.emit(str(payload[0]), str(payload[1]))
