"""Settings and live PlumbCenter provider sync view."""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import QFileSystemWatcher, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from plumbstudio import providers, settings_sync
from plumbstudio.ui.theme import status_pill_colors


class SettingsWidget(QWidget):
    """Live PlumbCenter ~/.plumbnote/providers.json monitor and app preferences."""

    providers_reloaded = Signal(int)
    ai_default_changed = Signal(bool)
    preferred_provider_changed = Signal(str)
    theme_requested = Signal(str)

    def __init__(
        self,
        providers_path: Optional[str | Path] = None,
        theme_mode: str = "dark",
        parent: Optional[QWidget] = None,
        settings_path: Optional[str | Path] = None,
    ) -> None:
        super().__init__(parent)
        self._providers_path = (
            Path(providers_path)
            if providers_path is not None
            else providers.default_providers_path()
        )
        self._settings_path = (
            Path(settings_path)
            if settings_path is not None
            else settings_sync.default_settings_path()
        )
        self._theme_mode = theme_mode
        self.setObjectName("settingsView")
        self.setAccessibleName("Settings and AI Providers")
        self.setAccessibleDescription(
            "Configure PlumbCenter AI providers, fallback behavior, and appearance."
        )

        # -- PlumbCenter provider sync group -------------------------------
        self.path_label = QLabel(str(self._providers_path))
        self.path_label.setObjectName("settingsProvidersPath")
        self.path_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.path_label.setAccessibleName("PlumbCenter providers file path")

        self.sync_status_label = QLabel()
        self.sync_status_label.setObjectName("statusPill")
        self.sync_status_label.setAccessibleName("Provider sync status")

        self.reload_btn = QPushButton("Reload Providers")
        self.reload_btn.setObjectName("settingsReloadProvidersBtn")
        self.reload_btn.setAccessibleName("Reload PlumbCenter providers")
        self.reload_btn.setToolTip("Re-read ~/.plumbnote/providers.json from disk")

        self.providers_table = QTableWidget(0, 5)
        self.providers_table.setObjectName("settingsProvidersTable")
        self.providers_table.setAccessibleName("Configured AI providers table")
        self.providers_table.setHorizontalHeaderLabels(
            ["Provider", "Type", "Model", "Key Status", "Default"]
        )
        self.providers_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.Stretch
        )
        self.providers_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.providers_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.providers_table.setMinimumHeight(140)

        self.ai_default_checkbox = QCheckBox(
            "Enable AI-assisted draft generation by default"
        )
        self.ai_default_checkbox.setObjectName("settingsAiDefaultCheckbox")
        self.ai_default_checkbox.setAccessibleName(
            "Enable AI-assisted draft generation by default"
        )

        self.preferred_provider_combo = QComboBox()
        self.preferred_provider_combo.setObjectName("settingsPreferredProviderCombo")
        self.preferred_provider_combo.setAccessibleName("Preferred AI provider")
        self.preferred_provider_combo.setMinimumWidth(260)

        self.fallback_note = QLabel(
            "Graceful fallback: if no provider is configured, an API key is missing, "
            "or the network is unavailable, PlumbStudio automatically falls back to "
            "deterministic local channel templates."
        )
        self.fallback_note.setObjectName("mutedLabel")
        self.fallback_note.setWordWrap(True)

        header_row = QHBoxLayout()
        header_row.addWidget(self.sync_status_label)
        header_row.addStretch()
        header_row.addWidget(self.reload_btn)

        sync_form = QFormLayout()
        sync_form.addRow("PlumbCenter config", self.path_label)
        sync_form.addRow("Preferred provider", self.preferred_provider_combo)

        providers_group = QGroupBox("PlumbCenter AI Providers (~/.plumbnote/providers.json)")
        providers_layout = QVBoxLayout(providers_group)
        providers_layout.addLayout(header_row)
        providers_layout.addLayout(sync_form)
        providers_layout.addWidget(self.ai_default_checkbox)
        providers_layout.addWidget(self.providers_table)
        providers_layout.addWidget(self.fallback_note)

        # -- Appearance & accessibility group ------------------------------
        self.theme_combo = QComboBox()
        self.theme_combo.setObjectName("settingsThemeCombo")
        self.theme_combo.setAccessibleName("Application color theme")
        self.theme_combo.addItem("Dark", "dark")
        self.theme_combo.addItem("Light", "light")
        self.theme_combo.setCurrentIndex(0 if theme_mode == "dark" else 1)

        a11y_note = QLabel(
            "High-DPI scaling (PassThrough rounding), full keyboard navigation "
            "(Ctrl+1..4 pages, Ctrl+T theme, Ctrl+Return generate), and screen-reader "
            "accessible labels are enabled."
        )
        a11y_note.setObjectName("mutedLabel")
        a11y_note.setWordWrap(True)

        appearance_form = QFormLayout()
        appearance_form.addRow("Theme", self.theme_combo)
        appearance_group = QGroupBox("Appearance && Accessibility")
        appearance_layout = QVBoxLayout(appearance_group)
        appearance_layout.addLayout(appearance_form)
        appearance_layout.addWidget(a11y_note)

        layout = QVBoxLayout(self)
        layout.addWidget(providers_group)
        layout.addWidget(appearance_group)
        layout.addStretch()

        # -- Live filesystem watcher ---------------------------------------
        self._watcher = QFileSystemWatcher(self)
        self._watcher.fileChanged.connect(self._on_watched_change)
        self._watcher.directoryChanged.connect(self._on_watched_change)
        self._configure_watcher()

        # -- Signals -------------------------------------------------------
        self.reload_btn.clicked.connect(lambda _checked=False: self.reload_providers())
        self.ai_default_checkbox.toggled.connect(self.ai_default_changed.emit)
        self.preferred_provider_combo.currentIndexChanged.connect(
            self._on_preferred_changed
        )
        self.theme_combo.currentIndexChanged.connect(self._on_theme_changed)

        self.reload_providers()

    @property
    def providers_path(self) -> Path:
        return self._providers_path

    def set_providers_path(self, path: str | Path) -> None:
        self._providers_path = Path(path)
        self.path_label.setText(str(self._providers_path))
        self._configure_watcher()
        self.reload_providers()

    def set_theme_mode(self, mode: str) -> None:
        self._theme_mode = mode
        idx = self.theme_combo.findData(mode)
        if idx >= 0 and self.theme_combo.currentIndex() != idx:
            self.theme_combo.blockSignals(True)
            self.theme_combo.setCurrentIndex(idx)
            self.theme_combo.blockSignals(False)
        self._style_sync_pill(self.providers_table.rowCount() > 0)

    def _configure_watcher(self) -> None:
        watched_files = self._watcher.files()
        if watched_files:
            self._watcher.removePaths(watched_files)
        watched_dirs = self._watcher.directories()
        if watched_dirs:
            self._watcher.removePaths(watched_dirs)
        for file_path in (self._providers_path, self._settings_path):
            if file_path.exists():
                self._watcher.addPath(str(file_path))
        for dir_path in {self._providers_path.parent, self._settings_path.parent}:
            if dir_path.exists():
                self._watcher.addPath(str(dir_path))

    def _on_watched_change(self, changed_path: str) -> None:
        self._configure_watcher()
        changed = Path(changed_path)
        if changed == self._settings_path or changed == self._settings_path.parent:
            self.sync_shared_theme()
        if changed == self._providers_path or changed == self._providers_path.parent:
            self.reload_providers()

    def sync_shared_theme(self) -> Optional[str]:
        """Read ~/.plumbnote/settings.json and emit theme_requested if theme changed."""
        shared_theme = settings_sync.load_shared_theme(self._settings_path)
        if shared_theme and shared_theme != self._theme_mode:
            self.set_theme_mode(shared_theme)
            self.theme_requested.emit(shared_theme)
        return shared_theme

    def _key_status(self, meta: dict) -> str:
        if not meta.get("needs_key", True) or meta.get("type") == "ollama":
            return "Local (no key needed)"
        secret_method = meta.get("secret", "keyring")
        key_env = meta.get("key_env", "")
        if key_env:
            import os

            if os.environ.get(key_env):
                return f"Configured ({secret_method}/env)"
        return f"Via {secret_method}"

    def reload_providers(self) -> int:
        """Reload ~/.plumbnote/providers.json and refresh the UI table."""
        self._configure_watcher()
        config = providers.load_providers(str(self._providers_path))
        raw_providers = config.get("providers", {})
        defaults = config.get("defaults", {}) or {}
        default_id = (
            defaults.get(providers.APP_ID)
            or defaults.get("default")
            or defaults.get("provider")
            or ""
        )
        enabled_items = [
            (pid, meta)
            for pid, meta in raw_providers.items()
            if isinstance(meta, dict) and meta.get("enabled", True)
        ]

        self.providers_table.setRowCount(len(enabled_items))
        prev_choice = self.preferred_provider_combo.currentData()
        self.preferred_provider_combo.blockSignals(True)
        self.preferred_provider_combo.clear()

        if not enabled_items:
            self.preferred_provider_combo.addItem(
                "Local template fallback (no providers configured)", ""
            )
            self.sync_status_label.setText("Not configured · Local template fallback")
            self._style_sync_pill(False)
        else:
            default_idx = 0
            for row, (pid, meta) in enumerate(enabled_items):
                name = str(meta.get("name") or pid)
                ptype = str(meta.get("type") or "")
                model = str(meta.get("default_model") or "(default)")
                is_default = pid == default_id
                values = [
                    name,
                    ptype,
                    model,
                    self._key_status(meta),
                    "Yes" if is_default else "",
                ]
                for col, text in enumerate(values):
                    self.providers_table.setItem(row, col, QTableWidgetItem(text))
                label = f"{name} ({model})"
                self.preferred_provider_combo.addItem(label, pid)
                if is_default:
                    default_idx = row
            idx = (
                self.preferred_provider_combo.findData(prev_choice)
                if prev_choice
                else -1
            )
            self.preferred_provider_combo.setCurrentIndex(
                idx if idx >= 0 else default_idx
            )
            self.sync_status_label.setText(
                f"Synced · {len(enabled_items)} provider(s) available"
            )
            self._style_sync_pill(True)

        self.preferred_provider_combo.blockSignals(False)
        self.providers_reloaded.emit(len(enabled_items))
        return len(enabled_items)

    def _style_sync_pill(self, active: bool) -> None:
        colors = status_pill_colors(self._theme_mode)  # type: ignore[arg-type]
        if active:
            self.sync_status_label.setStyleSheet(
                f"background: {colors['pass_bg']}; color: {colors['pass_fg']};"
            )
        else:
            self.sync_status_label.setStyleSheet(
                f"background: {colors['accent_bg']}; color: {colors['accent_fg']};"
            )

    def _on_preferred_changed(self, _index: int) -> None:
        name = self.preferred_provider_combo.currentData()
        if isinstance(name, str) and name:
            self.preferred_provider_changed.emit(name)

    def _on_theme_changed(self, _index: int) -> None:
        mode = self.theme_combo.currentData()
        if isinstance(mode, str):
            self.theme_requested.emit(mode)
