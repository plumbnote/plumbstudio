"""PlumbStudio main application window."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QByteArray, QSettings, QSize, Qt, Signal
from PySide6.QtGui import QAction, QKeySequence, QUndoStack
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QScrollArea,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from plumbstudio import __version__, updater
from plumbstudio.backup import (
    export_workspace_backup,
    restore_workspace_backup,
    safety_backup_path,
    rollback_workspace_files,
    snapshot_workspace_files,
)
from plumbstudio.brands import (
    DEMO_BRAND_ID,
    clear_demo_data,
    demo_brand,
    demo_draft_ids,
    has_demo_data,
    legacy_owner,
)
from plumbstudio.exporter import write_campaign_html, write_campaign_markdown
from plumbstudio.models import BrandProfile
from plumbstudio.queue import EditorialQueue, default_workspace_path, open_workspace
from plumbstudio.scheduler import LocalSchedulingAdapter, schedules_path_for
from plumbstudio.settings_sync import default_settings_path, load_shared_theme, save_shared_theme
from plumbstudio.templates import list_starter_templates, populate_sample_workspace
from plumbstudio.ui.brand_dialog import BrandProfileDialog
from plumbstudio.ui.brief_workspace import BriefWorkspaceWidget
from plumbstudio.ui.briefs import STORE_ERRORS, open_brief_store
from plumbstudio.ui.command_palette import CommandPaletteDialog, PaletteCommand
from plumbstudio.ui.draft_composer import DraftComposerWidget
from plumbstudio.ui.guide_dialog import GuideDialog
from plumbnote_common.design import SIDEBAR_WIDTH
from plumbnote_common.qt.widgets import Banner
from plumbstudio.ui.icons import app_icon, nav_icon
from plumbstudio.ui.schedule_board import ScheduleBoardWidget
from plumbstudio.ui.search_bar import GlobalSearchBar
from plumbstudio.ui.settings_view import SettingsWidget
from plumbstudio.ui.theme import apply_theme, get_tokens

NAV_PAGES = (
    ("Brief & Brand", "brief"),
    ("Drafts & Review", "drafts"),
    ("Schedule", "schedule"),
    ("Settings", "settings"),
)


def _check_workspace_file(path: Path) -> None:
    """Refuse to open some other JSON file, which saving would overwrite."""
    if not path.exists():
        return
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("drafts"), dict):
        raise ValueError(f"{path.name} is not a PlumbStudio workspace file.")


class PlumbStudioMainWindow(QMainWindow):
    """Shell with navigation, workspace selection, and themed views."""

    update_checked = Signal(str)  # emitted from the update-check thread; Qt queues it to the GUI thread

    def __init__(
        self,
        workspace_path: Optional[str] = None,
        theme_mode: Optional[str] = None,
        providers_path: Optional[str | Path] = None,
        settings_path: Optional[str | Path] = None,
        ui_state_path: Optional[str | Path] = None,
    ) -> None:
        super().__init__()
        self._settings_path = (
            Path(settings_path)
            if settings_path is not None
            else default_settings_path()
        )
        self._ui_state_path = Path(ui_state_path) if ui_state_path is not None else None
        resolved_theme = theme_mode or load_shared_theme(self._settings_path) or "dark"
        self._theme_mode = resolved_theme
        self._workspace_path = Path(workspace_path) if workspace_path else default_workspace_path()[0]
        self._queue, self._scheduler = self._load_workspace(self._workspace_path)

        self.setWindowTitle(f"PlumbStudio {__version__}")
        self.setAccessibleName("PlumbStudio Main Window")
        self.setWindowIcon(app_icon())
        self.resize(1280, 820)

        self.undo_stack = QUndoStack(self)
        self.stack = QStackedWidget()
        self.stack.setAccessibleName("Workspace content views")
        self.brief_view = BriefWorkspaceWidget(
            self._queue, providers_path=providers_path, undo_stack=self.undo_stack
        )
        self.draft_view = DraftComposerWidget(
            self._queue,
            theme_mode=self._theme_mode,
            undo_stack=self.undo_stack,
            scheduler=self._scheduler,
        )
        self.schedule_view = ScheduleBoardWidget(self._queue, self._scheduler)
        self.schedule_view.set_theme_mode(self._theme_mode)
        self.settings_view = SettingsWidget(
            providers_path=providers_path,
            theme_mode=self._theme_mode,
            settings_path=self._settings_path,
        )
        self.stack.addWidget(self.brief_view)  # already scrolls inside
        for view in (self.draft_view, self.schedule_view, self.settings_view):
            # A scroll area per page, so the widest page no longer sets the window's
            # minimum size (it was ~1200 px, too wide for a 1366 px laptop at 125%).
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.NoFrame)
            scroll.setWidget(view)
            self.stack.addWidget(scroll)

        self.nav_list = QListWidget()
        self.nav_list.setObjectName("navList")
        self.nav_list.setAccessibleName("Primary navigation")
        self.nav_list.setAccessibleDescription(
            "Switch between Brief & Brand, Drafts & Review, Schedule, and Settings."
        )
        self.nav_list.setIconSize(QSize(16, 16))
        for label, _icon in NAV_PAGES:
            item = QListWidgetItem(label)
            item.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            self.nav_list.addItem(item)
        self.nav_list.setCurrentRow(0)

        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(SIDEBAR_WIDTH)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(12, 12, 12, 12)
        logo = QLabel()
        logo.setPixmap(app_icon().pixmap(24, 24))
        title = QLabel("PlumbStudio")
        title.setObjectName("brandTitle")
        title_row = QHBoxLayout()
        title_row.setContentsMargins(4, 0, 4, 12)
        title_row.setSpacing(8)
        title_row.addWidget(logo)
        title_row.addWidget(title)
        title_row.addStretch()
        side_layout.addLayout(title_row)
        brand_label = QLabel("Brand")
        brand_label.setProperty("role", "muted")
        self.brand_combo = QComboBox()
        self.brand_combo.setObjectName("brandCombo")
        self.brand_combo.setAccessibleName("Active brand")
        self.brand_combo.setToolTip("Briefs and drafts belong to the brand selected here")
        self.brand_combo.setMinimumContentsLength(10)
        self.brand_combo.activated.connect(lambda _index: self._on_brand_chosen())
        self.edit_brand_btn = QPushButton("Edit")
        self.new_brand_btn = QPushButton("New brand")
        for button, name in ((self.edit_brand_btn, "editBrandBtn"), (self.new_brand_btn, "newBrandBtn")):
            button.setObjectName(name)
            button.setProperty("variant", "ghost")
            button.setProperty("size", "sm")
        self.edit_brand_btn.setAccessibleName("Edit the active brand profile")
        self.new_brand_btn.setAccessibleName("Create a new brand profile")
        self.edit_brand_btn.clicked.connect(lambda _checked=False: self.edit_brand())
        self.new_brand_btn.clicked.connect(lambda _checked=False: self.create_brand())
        brand_buttons = QHBoxLayout()
        brand_buttons.setContentsMargins(0, 0, 0, 0)
        brand_buttons.addWidget(self.edit_brand_btn)
        brand_buttons.addWidget(self.new_brand_btn)
        side_layout.addWidget(brand_label)
        side_layout.addWidget(self.brand_combo)
        side_layout.addLayout(brand_buttons)
        side_layout.addSpacing(8)
        side_layout.addWidget(self.nav_list, stretch=1)
        self.guide_button = QPushButton("Guide")
        self.guide_button.setObjectName("sidebarGuideBtn")
        self.guide_button.setProperty("variant", "ghost")
        self.guide_button.setProperty("size", "sm")
        self.guide_button.setAccessibleName("Open the guide for this screen")
        self.guide_button.setToolTip("Guided tour of the screen you are on (F1 or ?)")
        self.guide_button.clicked.connect(lambda _checked=False: self.open_guide())
        side_layout.addWidget(self.guide_button)
        theme_button = self.theme_button = QPushButton("Toggle dark / light")
        theme_button.setProperty("variant", "ghost")
        theme_button.setProperty("size", "sm")
        theme_button.setAccessibleName("Toggle dark and light color theme")
        theme_button.setToolTip("Switch between dark and light themes (Ctrl+T)")
        theme_button.clicked.connect(lambda _checked=False: self._toggle_theme())
        side_layout.addWidget(theme_button)
        self._apply_nav_icons()

        self.search_bar = GlobalSearchBar(self._search_sources)
        self.search_bar.hit_activated.connect(self._on_search_hit)

        right_pane = QWidget()
        right_layout = QVBoxLayout(right_pane)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)
        right_layout.addWidget(self.search_bar)
        self.demo_banner = Banner(
            "info",
            "Demo data: this is the sample brand. Your own brands never show it.",
            "Clear demo data",
            parent=self,
        )
        self.demo_banner.setObjectName("demoBanner")
        self.demo_banner.action_clicked.connect(lambda: self.clear_demo_data())
        self.demo_banner.hide()
        right_layout.addWidget(self.demo_banner)
        right_layout.addWidget(self.stack, stretch=1)

        body = QWidget()
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.addWidget(sidebar)
        body_layout.addWidget(right_pane, stretch=1)
        self.setCentralWidget(body)

        self.status_label = QLabel()
        self.status_label.setProperty("role", "muted")
        status = QStatusBar()
        status.addPermanentWidget(self.status_label)
        self.setStatusBar(status)

        self._build_menus()

        self.nav_list.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.brief_view.drafts_generated.connect(self._on_drafts_generated)
        self.brief_view.sample_workspace_requested.connect(self._load_sample_interactive)
        self.brief_view.create_brand_requested.connect(lambda: self.create_brand())
        self.schedule_view.status_message.connect(self._show_message)
        self.draft_view.draft_updated.connect(self._on_draft_updated)
        self.draft_view.load_sample_requested.connect(
            lambda: self._load_sample_interactive()
        )
        self.draft_view.go_to_brief_requested.connect(
            lambda: self.nav_list.setCurrentRow(0)
        )
        self.schedule_view.schedules_changed.connect(self._on_schedules_changed)
        self.settings_view.providers_reloaded.connect(self._on_providers_reloaded)
        self.settings_view.ai_default_changed.connect(self.brief_view.ai_toggle.setChecked)
        self.settings_view.preferred_provider_changed.connect(
            self.brief_view.select_provider
        )
        self.settings_view.theme_requested.connect(
            lambda mode: self.apply_theme_mode(mode, persist_shared=True)
        )

        self.restore_ui_state()
        self.reload_brands()
        self._update_status()

    def _build_menus(self) -> None:
        file_menu = self.menuBar().addMenu("&File")
        for text, shortcut, slot in (
            ("New workspace…", QKeySequence.New, self._new_workspace),
            ("Open workspace…", QKeySequence.Open, self._pick_workspace),
            ("Load sample workspace", QKeySequence("Ctrl+Shift+S"), self._load_sample_interactive),
            ("Clear demo data…", QKeySequence(), self.clear_demo_data),
            ("Reload from disk", QKeySequence(Qt.Key_F5), self._reload_workspace),
            ("Export campaign as Markdown…", QKeySequence("Ctrl+Shift+M"), self._export_campaign_markdown_dialog),
            ("Export campaign as HTML…", QKeySequence("Ctrl+Shift+H"), self._export_campaign_html_dialog),
            ("Backup workspace (.zip)…", QKeySequence("Ctrl+Shift+B"), self._backup_workspace_dialog),
            ("Restore workspace (.zip)…", QKeySequence("Ctrl+Shift+R"), self._restore_workspace_dialog),
            ("Quit", QKeySequence("Ctrl+Q"), self.close),
        ):
            action = QAction(text, self)
            action.setShortcut(shortcut)
            action.triggered.connect(lambda _checked=False, fn=slot: fn())
            file_menu.addAction(action)

        edit_menu = self.menuBar().addMenu("&Edit")
        self.undo_action = QAction("Undo", self)
        self.undo_action.setObjectName("undoAction")
        self.undo_action.setShortcut(QKeySequence.Undo)
        self.undo_action.triggered.connect(lambda _checked=False: self.undo())
        edit_menu.addAction(self.undo_action)

        self.redo_action = QAction("Redo", self)
        self.redo_action.setObjectName("redoAction")
        self.redo_action.setShortcuts([QKeySequence.Redo, QKeySequence("Ctrl+Y")])
        self.redo_action.triggered.connect(lambda _checked=False: self.redo())
        edit_menu.addAction(self.redo_action)

        view_menu = self.menuBar().addMenu("&View")
        palette_action = QAction("Command Palette…", self)
        palette_action.setObjectName("commandPaletteAction")
        palette_action.setShortcut(QKeySequence("Ctrl+K"))
        palette_action.triggered.connect(lambda _checked=False: self.open_command_palette())
        view_menu.addAction(palette_action)

        search_action = QAction("Global Search", self)
        search_action.setObjectName("globalSearchAction")
        search_action.setShortcut(QKeySequence("Ctrl+F"))
        search_action.triggered.connect(lambda _checked=False: self.search_bar.focus_search())
        view_menu.addAction(search_action)
        view_menu.addSeparator()
        for index, (label, _icon) in enumerate(NAV_PAGES):
            action = QAction(label.replace("&", "&&"), self)
            action.setShortcut(QKeySequence(f"Ctrl+{index + 1}"))
            action.triggered.connect(
                lambda _checked=False, row=index: self.nav_list.setCurrentRow(row)
            )
            view_menu.addAction(action)
        view_menu.addSeparator()
        theme_action = QAction("Toggle Dark/Light", self)
        theme_action.setObjectName("themeToggleAction")
        theme_action.setShortcut(QKeySequence("Ctrl+T"))
        theme_action.triggered.connect(lambda _checked=False: self._toggle_theme())
        view_menu.addAction(theme_action)

        help_menu = self.menuBar().addMenu("&Help")
        guide_action = QAction("Guide and tours", self)
        guide_action.setObjectName("guideAction")
        guide_action.setShortcuts([QKeySequence("?"), QKeySequence(Qt.Key_F1)])
        guide_action.triggered.connect(lambda _checked=False: self.open_guide())
        help_menu.addAction(guide_action)
        help_menu.addSeparator()
        self.update_check_action = QAction("Check for updates on startup", self)
        self.update_check_action.setObjectName("updateCheckAction")
        self.update_check_action.setCheckable(True)
        self.update_check_action.setChecked(self.update_check_enabled())
        self.update_check_action.toggled.connect(self.set_update_check_enabled)
        help_menu.addAction(self.update_check_action)
        check_now = QAction("Check for updates now", self)
        check_now.triggered.connect(lambda _checked=False: self.start_update_check(manual=True))
        help_menu.addAction(check_now)
        self.update_checked.connect(self._show_message)

    def open_guide(self) -> GuideDialog:
        """F1, ? or the sidebar Guide button: the tour of the screen on show, without leaving it.

        Stepping through a tour (Next, Back, another tour) then switches to the screen it describes.
        """
        if getattr(self, "_guide", None) is None:
            self._guide = GuideDialog(self.nav_list.setCurrentRow, self)
        self._guide.open_at_page(max(self.nav_list.currentRow(), 0))
        self._guide.show()
        self._guide.raise_()
        self._guide.activateWindow()
        return self._guide

    def show_first_run_guide(self) -> bool:
        """Open the guide once, on the first launch only. Returns whether it opened."""
        settings = self._qsettings()
        if str(settings.value("guide/first_run_shown", "false")).lower() == "true":
            return False
        settings.setValue("guide/first_run_shown", "true")
        self.open_guide()
        return True

    # -- brands ------------------------------------------------------------

    def _brand_store(self):
        return open_brief_store(self._queue)

    @property
    def active_brand(self) -> Optional[BrandProfile]:
        return self._active_brand

    def reload_brands(self) -> None:
        """Read the workspace's brands and show the active one on every page."""
        try:
            brands, active = self._brand_store().load_brands()
        except STORE_ERRORS as exc:
            brands, active = [], ""
            self._show_message(f"Could not read the brand profiles: {exc}")
        self._brands = brands
        self._active_brand = next((b for b in brands if b.brand_id == active), None)
        self.brand_combo.blockSignals(True)
        self.brand_combo.clear()
        for brand in brands:
            self.brand_combo.addItem(brand.label, brand.brand_id)
        if not brands:
            self.brand_combo.addItem("No brand yet", "")
        self.brand_combo.setCurrentIndex(max(self.brand_combo.findData(active), 0))
        self.brand_combo.setEnabled(bool(brands))
        self.brand_combo.blockSignals(False)
        self.edit_brand_btn.setEnabled(self._active_brand is not None)
        self.brief_view.set_brand(self._active_brand)
        owner = legacy_owner(brands)
        self.draft_view.set_brand(self._active_brand, owner)
        self.schedule_view.set_brand(self._active_brand, owner)
        self.demo_banner.setVisible(bool(self._active_brand and self._active_brand.demo))

    def select_brand(self, brand_id: str) -> None:
        if not self.draft_view.confirm_discard():
            self.reload_brands()  # put the combo back
            return
        try:
            self._brand_store().set_active_brand(brand_id)
        except STORE_ERRORS as exc:
            QMessageBox.warning(self, "Switch brand failed", str(exc))
        self.reload_brands()
        self._update_status()

    def _on_brand_chosen(self) -> None:
        brand_id = self.brand_combo.currentData()
        if brand_id and (self._active_brand is None or brand_id != self._active_brand.brand_id):
            self.select_brand(brand_id)

    def save_brand(self, brand: BrandProfile) -> None:
        """Store a brand profile and make it the active brand."""
        self._brand_store().upsert_brand(brand)
        self.reload_brands()
        self._update_status()
        self._show_message(f"Brand '{brand.name}' saved and selected.")

    def create_brand(self) -> Optional[BrandProfile]:
        dialog = BrandProfileDialog(parent=self)
        if dialog.exec() != QDialog.Accepted:
            return None
        brand = dialog.profile()
        try:
            self.save_brand(brand)
        except STORE_ERRORS as exc:
            QMessageBox.warning(self, "Save brand failed", str(exc))
            return None
        self.nav_list.setCurrentRow(0)
        return brand

    def edit_brand(self) -> Optional[BrandProfile]:
        if self._active_brand is None:
            return self.create_brand()
        dialog = BrandProfileDialog(self._active_brand, parent=self)
        if dialog.exec() != QDialog.Accepted:
            return None
        brand = dialog.profile()
        try:
            self.save_brand(brand)
        except STORE_ERRORS as exc:
            QMessageBox.warning(self, "Save brand failed", str(exc))
            return None
        return brand

    def clear_demo_data(self, confirm: bool = True) -> int:
        """Delete the demo brand with its drafts, schedules and brief. Returns drafts removed."""
        store = self._brand_store()
        try:
            if not has_demo_data(self._queue, store):
                self._show_message("There is no demo data in this workspace.")
                return 0
        except STORE_ERRORS as exc:
            QMessageBox.warning(self, "Clear demo data failed", str(exc))
            return 0
        count = len(demo_draft_ids(self._queue))
        if confirm and QMessageBox.question(
            self,
            "Clear demo data?",
            f"Delete the demo brand and its {count} sample draft(s), their schedules and the sample brief?\n\n"
            "Your own brands and drafts are not touched.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        ) != QMessageBox.Yes:
            return 0
        if not self.draft_view.confirm_discard():
            return 0
        try:
            removed = clear_demo_data(self._queue, self._scheduler, store)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Clear demo data failed", str(exc))
            return 0
        self.undo_stack.clear()  # snapshots may hold the deleted drafts
        self.reload_brands()
        self.draft_view.refresh_channel_filter()
        self.draft_view.refresh_queue_list()
        self.schedule_view.refresh()
        self._update_status()
        self._show_message(f"Cleared demo data: {removed} draft(s) removed.")
        return removed

    def update_check_enabled(self) -> bool:
        if updater.disabled_by_env():
            return False
        return str(self._qsettings().value("updates/check_on_startup", "true")).lower() == "true"

    def set_update_check_enabled(self, enabled: bool) -> None:
        self._qsettings().setValue("updates/check_on_startup", "true" if enabled else "false")

    def start_update_check(self, manual: bool = False, check=updater.check) -> Optional[threading.Thread]:
        """Ask GitHub for the latest release on a background thread; never blocks the window."""
        if not manual and not self.update_check_enabled():
            return None

        def emit(message: str) -> None:
            try:
                self.update_checked.emit(message)
            except RuntimeError:  # the window was closed while GitHub answered
                pass

        def run() -> None:
            try:
                info = check()
            except updater.UpdateCheckError as exc:
                if manual:
                    emit(f"Update check failed: {exc}")
                return
            if manual or info.update_available:
                emit(info.message)

        thread = threading.Thread(target=run, name="plumbstudio-update-check", daemon=True)
        thread.start()
        return thread

    @property
    def queue(self) -> EditorialQueue:
        return self._queue

    @property
    def scheduler(self) -> LocalSchedulingAdapter:
        return self._scheduler

    @property
    def theme_mode(self) -> str:
        return self._theme_mode

    @property
    def workspace_path(self) -> Path:
        return self._workspace_path

    @staticmethod
    def _load_workspace(path: Path):
        _check_workspace_file(path)
        return open_workspace(str(path))

    def set_workspace_path(self, path: str | Path) -> None:
        """Switch workspaces. Raises, leaving the current one open, if unreadable."""
        path = Path(path)
        queue, scheduler = self._load_workspace(path)
        self._workspace_path = path
        self._queue, self._scheduler = queue, scheduler
        self.brief_view.set_queue(queue)
        self.draft_view.set_queue(queue)
        self.draft_view.set_scheduler(scheduler)
        self.schedule_view.set_context(queue, scheduler)
        # Undo commands hold snapshots of the previous workspace; replaying them
        # here would write that data over the newly opened one.
        self.undo_stack.clear()
        self.reload_brands()
        self._update_status()
        if self.brief_view.preset_warning:
            self._show_message(self.brief_view.preset_warning)

    def import_brief_on_launch(self, brief_path: str | Path) -> None:
        """Import a brief JSON file into BriefWorkspaceWidget and focus Brief & Brand."""
        self.brief_view.load_from_path(brief_path)
        self.nav_list.setCurrentRow(0)
        self._show_message(f"Imported brief from {Path(brief_path).name}.")

    def open_workspace(self, path: str | Path) -> bool:
        """Interactive workspace switch: confirms unsaved edits, reports errors."""
        if not self.draft_view.confirm_discard():
            return False
        try:
            self.set_workspace_path(path)
        except Exception as exc:  # unreadable or corrupt workspace files
            QMessageBox.warning(self, "Open workspace failed", str(exc))
            return False
        return True

    def apply_theme_mode(self, mode: str, persist_shared: bool = False) -> None:
        self._theme_mode = mode
        instance = QApplication.instance()
        if instance is not None:
            apply_theme(instance, mode)
        self._apply_nav_icons()
        self.draft_view.set_theme_mode(mode)
        self.schedule_view.set_theme_mode(mode)
        self.settings_view.set_theme_mode(mode)
        if persist_shared:
            try:
                save_shared_theme(mode, self._settings_path)
            except (OSError, ValueError):
                pass  # an unreadable shared file is left alone rather than overwritten
        self._update_status()

    def _apply_nav_icons(self) -> None:
        tokens = get_tokens(self._theme_mode)
        for row, (_label, name) in enumerate(NAV_PAGES):
            self.nav_list.item(row).setIcon(nav_icon(name, tokens.text_muted, tokens.text_primary))
        self.theme_button.setIcon(nav_icon("sun" if tokens.name == "dark" else "moon", tokens.text_muted))

    def _toggle_theme(self) -> None:
        # From "system" too: switch to the opposite of what is on screen now.
        self.apply_theme_mode(
            "light" if get_tokens(self._theme_mode).name == "dark" else "dark",
            persist_shared=True,
        )

    def follow_system_theme(self) -> None:
        """The OS switched between dark and light: restyle if the preference is "system"."""
        if self._theme_mode == "system":
            self.apply_theme_mode("system")

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        super().resizeEvent(event)
        page_width = event.size().width() - SIDEBAR_WIDTH - 32  # page margins and a scroll bar
        for view in (self.brief_view, self.draft_view, self.schedule_view):
            view.set_compact(page_width < view.COMPACT_BELOW)

    def _qsettings(self) -> QSettings:
        if self._ui_state_path is not None:
            self._ui_state_path.parent.mkdir(parents=True, exist_ok=True)
            return QSettings(str(self._ui_state_path), QSettings.IniFormat)
        return QSettings("Plumbnote", "PlumbStudio")

    def save_ui_state(self) -> None:
        """Persist window geometry and splitter sizes across launches."""
        store = self._qsettings()
        store.setValue("window/geometry", self.saveGeometry())
        store.setValue("drafts/main_splitter", self.draft_view.main_splitter.saveState())
        store.setValue("drafts/review_splitter", self.draft_view.review_splitter.saveState())
        store.sync()

    def restore_ui_state(self) -> None:
        """Restore saved window geometry and splitter sizes if present."""
        store = self._qsettings()
        geom = store.value("window/geometry")
        if isinstance(geom, QByteArray) and not geom.isEmpty():
            self.restoreGeometry(geom)
        main_sp = store.value("drafts/main_splitter")
        if isinstance(main_sp, QByteArray) and not main_sp.isEmpty():
            self.draft_view.main_splitter.restoreState(main_sp)
        rev_sp = store.value("drafts/review_splitter")
        if isinstance(rev_sp, QByteArray) and not rev_sp.isEmpty():
            self.draft_view.review_splitter.restoreState(rev_sp)

    def build_palette_commands(self) -> list[PaletteCommand]:
        """Return commands exposed in the Ctrl+K Command Palette."""
        return [
            PaletteCommand(
                "nav.brief",
                "Go to Brief & Brand",
                "Edit product brief, brand voice, and generate drafts",
                lambda: self.nav_list.setCurrentRow(0),
                "Ctrl+1",
            ),
            PaletteCommand(
                "nav.drafts",
                "Go to Drafts & Review",
                "Compare channel drafts, revision diffs, and approve copy",
                lambda: self.nav_list.setCurrentRow(1),
                "Ctrl+2",
            ),
            PaletteCommand(
                "nav.schedule",
                "Go to Schedule",
                "Schedule approved drafts, mark them posted and export the calendar",
                lambda: self.nav_list.setCurrentRow(2),
                "Ctrl+3",
            ),
            PaletteCommand(
                "nav.settings",
                "Go to Settings & Providers",
                "Inspect live PlumbCenter providers and preferences",
                lambda: self.nav_list.setCurrentRow(3),
                "Ctrl+4",
            ),
            PaletteCommand(
                "theme.toggle",
                "Toggle Dark / Light Theme",
                "Switch color theme and sync ~/.plumbnote/settings.json",
                self._toggle_theme,
                "Ctrl+T",
            ),
            PaletteCommand(
                "providers.reload",
                "Reload PlumbCenter Providers",
                "Re-read ~/.plumbnote/providers.json immediately",
                lambda: self.settings_view.reload_providers(),
            ),
            PaletteCommand(
                "export.markdown",
                "Export Campaign as Markdown",
                "Save all drafts, compliance checks, and schedules to .md",
                self._export_campaign_markdown_dialog,
                "Ctrl+Shift+M",
            ),
            PaletteCommand(
                "export.html",
                "Export Campaign as HTML",
                "Save a self-contained HTML campaign report",
                self._export_campaign_html_dialog,
                "Ctrl+Shift+H",
            ),
            PaletteCommand(
                "workspace.sample",
                "Load Sample Workspace",
                "Add a sample brief, drafts, one approval and one schedule (marked as sample data)",
                self._load_sample_interactive,
                "Ctrl+Shift+S",
            ),
            PaletteCommand(
                "edit.undo",
                "Undo",
                "Undo the last brief or draft edit",
                self.undo,
                "Ctrl+Z",
            ),
            PaletteCommand(
                "edit.redo",
                "Redo",
                "Redo the previously undone edit",
                self.redo,
                "Ctrl+Y",
            ),
            PaletteCommand(
                "workspace.open",
                "Open Workspace…",
                "Switch to another local PlumbStudio workspace.json",
                self._pick_workspace,
                "Ctrl+O",
            ),
            PaletteCommand(
                "workspace.reload",
                "Reload Workspace from Disk",
                "Refresh drafts and schedules from the current workspace",
                self._reload_workspace,
                "F5",
            ),
        ]

    def _undo_result(self, done: str, count_before: int) -> str:
        if self.undo_stack.count() < count_before:  # the step dropped itself (see undo_stack)
            return "Not changed: the workspace was edited after that step, so it can no longer be undone or redone."
        return done

    def undo(self) -> bool:
        """Undo the last snapshot on the shared QUndoStack (or focused text editor)."""
        if self.undo_stack.canUndo():
            before = self.undo_stack.count()
            self.undo_stack.undo()
            self._show_message(self._undo_result("Undid last edit.", before))
            return True
        focus = QApplication.focusWidget()
        if focus is not None and hasattr(focus, "undo"):
            focus.undo()
            return True
        return False

    def redo(self) -> bool:
        """Redo the last undone snapshot on the shared QUndoStack (or focused text editor)."""
        if self.undo_stack.canRedo():
            before = self.undo_stack.count()
            self.undo_stack.redo()
            self._show_message(self._undo_result("Redid edit.", before))
            return True
        focus = QApplication.focusWidget()
        if focus is not None and hasattr(focus, "redo"):
            focus.redo()
            return True
        return False

    def _load_sample_interactive(self, template_id: str = "field-notes-demo") -> int:
        """Menu/button entry point: the sample goes into the demo brand, never into real work."""
        if demo_draft_ids(self._queue):
            answer = QMessageBox.question(
                self,
                "Add another sample copy?",
                "The demo brand already holds the sample data. Loading it again adds 3 more sample "
                "drafts, one sample approval and one sample schedule to the demo brand.\n\n"
                "Your own brands are not touched either way.\n\nAdd them?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return 0
        return self.load_sample_workspace(template_id)

    def load_sample_workspace(self, template_id: str = "field-notes-demo") -> int:
        """Load the sample brief, drafts, approval and schedule into the demo brand, and select it."""
        store = open_brief_store(self._queue)
        try:
            brands, _active = store.load_brands()
            demo = next((b for b in brands if b.brand_id == DEMO_BRAND_ID), None) or demo_brand()
            store.upsert_brand(demo)  # the demo brand becomes the active one
        except STORE_ERRORS:
            pass
        brief, draft_count, sched_count = populate_sample_workspace(
            self._queue, self._scheduler, template_id=template_id, brand_id=DEMO_BRAND_ID
        )
        # Save the brief so per-draft tools (A/B scoring, link hygiene, the
        # compliance re-check) can find the CTA, product and channel limits.
        try:
            open_brief_store(self._queue).save_brief(brief)
        except STORE_ERRORS:
            pass
        self.reload_brands()
        self.brief_view.load_from_dict(brief.to_dict())
        self.draft_view.refresh_channel_filter()
        self.draft_view.refresh_queue_list()
        self.schedule_view.refresh()
        self.nav_list.setCurrentRow(1)
        self._show_message(
            f"Loaded sample data into the demo brand: {draft_count} drafts, {sched_count} schedule. "
            "The approval is marked 'Sample data', not a real sign-off. File > Clear demo data removes it."
        )
        return draft_count

    def create_command_palette(self) -> CommandPaletteDialog:
        return CommandPaletteDialog(self.build_palette_commands(), parent=self)

    def open_command_palette(self) -> int:
        dialog = self.create_command_palette()
        return dialog.exec()

    def export_campaign_markdown_to(self, path: str | Path) -> Path:
        out = write_campaign_markdown(
            path,
            self._queue.list_drafts(),
            schedules=self._scheduler.list_schedules(),
        )
        self._show_message(f"Exported Markdown campaign to {out.name}.")
        return out

    def export_campaign_html_to(self, path: str | Path) -> Path:
        out = write_campaign_html(
            path,
            self._queue.list_drafts(),
            schedules=self._scheduler.list_schedules(),
        )
        self._show_message(f"Exported HTML campaign to {out.name}.")
        return out

    def _search_sources(self):
        return (
            self._queue.list_drafts(),
            list_starter_templates(),
            self.brief_view._preset_manager.list_presets(),
        )

    def _on_search_hit(self, kind: str, item_id: str) -> None:
        if kind == "draft":
            self.nav_list.setCurrentRow(1)
            self.draft_view.select_draft(item_id)
        elif kind == "template":
            self.nav_list.setCurrentRow(0)
            self.brief_view.apply_starter_template(item_id)
        elif kind == "preset":
            self.nav_list.setCurrentRow(0)
            self.brief_view.apply_preset(item_id)

    def _backup_file_map(self) -> dict:
        """Archive name -> real path for the active workspace (any file name)."""
        store = open_brief_store(self._queue)
        return {
            "workspace.json": self._workspace_path,
            "schedules.json": schedules_path_for(self._workspace_path),
            "briefs.json": store.briefs_path,
            "brand.json": store.brand_path,
        }

    def backup_workspace_to(self, zip_path: str | Path) -> dict:
        manifest = export_workspace_backup(
            self._workspace_path.parent, zip_path, file_map=self._backup_file_map()
        )
        self._show_message(f"Backed up {len(manifest['files'])} file(s) to {Path(zip_path).name}.")
        return manifest

    def restore_workspace_from(self, zip_path: str | Path) -> Optional[list[str]]:
        """Restore a backup over the open workspace; returns None if the user cancels."""
        if not self.draft_view.confirm_discard():
            return None
        folder, file_map = self._workspace_path.parent, self._backup_file_map()
        safety = safety_backup_path(folder)
        has_work = bool(self.queue.list_drafts() or self.scheduler.list_schedules())
        if has_work and QMessageBox.question(
            self,
            "Replace current workspace?",
            f"Restoring replaces the {len(self.queue.list_drafts())} draft(s) and the schedule in this "
            f"workspace with the contents of {Path(zip_path).name}.\n\n"
            f"The current files are saved first as {safety.name}.\n\nContinue?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        ) != QMessageBox.Yes:
            return None
        snapshot = snapshot_workspace_files(folder, file_map)
        restored = restore_workspace_backup(zip_path, folder, file_map=file_map, safety_backup=safety)
        try:
            self.set_workspace_path(self._workspace_path)
        except Exception as exc:
            # The archive was intact but its contents don't load: undo the restore.
            rollback_workspace_files(snapshot)
            self.set_workspace_path(self._workspace_path)
            raise ValueError(f"The backup doesn't contain a usable workspace: {exc}") from exc
        kept = f" Previous files kept in {safety.name}." if safety.exists() else ""
        self._show_message(f"Restored {len(restored)} file(s) from {Path(zip_path).name}.{kept}")
        return restored

    def _backup_workspace_dialog(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Backup workspace", "plumbstudio-backup.zip", "ZIP Archive (*.zip)"
        )
        if path:
            try:
                self.backup_workspace_to(path)
            except OSError as exc:
                QMessageBox.warning(self, "Backup failed", str(exc))

    def _restore_workspace_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Restore workspace", "", "ZIP Archive (*.zip)"
        )
        if path:
            try:
                self.restore_workspace_from(path)
            except Exception as exc:  # same policy as open_workspace: never crash the slot
                QMessageBox.warning(self, "Restore failed", str(exc))

    def _export_campaign_dialog(self, kind: str, default: str, export) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, f"Export campaign as {kind}", default, f"{kind} (*{Path(default).suffix})"
        )
        if path:
            try:
                export(path)
            except (OSError, ValueError) as exc:  # ValueError: refused to overwrite a data file
                QMessageBox.warning(self, "Export failed", str(exc))

    def _export_campaign_markdown_dialog(self) -> None:
        self._export_campaign_dialog("Markdown", "campaign.md", self.export_campaign_markdown_to)

    def _export_campaign_html_dialog(self) -> None:
        self._export_campaign_dialog("HTML", "campaign.html", self.export_campaign_html_to)

    def _pick_workspace(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open workspace",
            str(self._workspace_path.parent),
            "Workspace JSON (*.json)",
        )
        if path:
            self.open_workspace(path)

    def _new_workspace(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self,
            "Choose a folder for the new workspace",
            str(self._workspace_path.parent),
        )
        if folder:
            # An existing workspace in that folder is opened, not replaced.
            self.open_workspace(Path(folder) / "workspace.json")

    def _reload_workspace(self) -> None:
        self.open_workspace(self._workspace_path)

    def _on_drafts_generated(self, count: int) -> None:
        self.draft_view.refresh_channel_filter()
        self.draft_view.refresh_queue_list()
        self.schedule_view.refresh()
        self.nav_list.setCurrentRow(1)
        message = f"Enqueued {count} draft(s) for review."
        if self.brief_view.last_notice:
            message = f"{message} {self.brief_view.last_notice}"
        self._show_message(message)

    def _on_draft_updated(self, _draft_id: str) -> None:
        self.schedule_view.refresh()
        self._update_status()

    def _on_schedules_changed(self) -> None:
        self.draft_view.refresh_queue_list()
        self._update_status()

    def _on_providers_reloaded(self, count: int) -> None:
        self.brief_view.refresh_providers()
        self._show_message(
            f"Synced {count} PlumbCenter provider(s)."
            if count
            else "No PlumbCenter providers configured; using local templates."
        )

    def _show_message(self, message: str) -> None:
        self.statusBar().showMessage(message, 10000)
        self._update_status()

    def _update_status(self) -> None:
        drafts = len(self._queue.list_drafts())
        scheduled = len(self._scheduler.list_schedules(status="scheduled"))
        delivered = len(self._scheduler.list_schedules(status="delivered"))
        brand = getattr(self, "_active_brand", None)
        self.status_label.setText(
            (f"Brand: {brand.label} · " if brand else "")
            + f"Workspace: {self._workspace_path.name} · "
            f"{drafts} drafts · {scheduled} scheduled · {delivered} marked posted"
        )
        self.status_label.setToolTip(str(self._workspace_path.resolve()))

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        if self.draft_view.confirm_discard():
            self.save_ui_state()
            event.accept()
        else:
            event.ignore()
