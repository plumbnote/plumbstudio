"""Brief and brand workspace widget."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import urlsplit

from PySide6.QtCore import QTimer, Signal
from plumbnote_common.qt.widgets import Banner, Spinner
from PySide6.QtGui import QUndoStack
from PySide6.QtWidgets import (
    QCheckBox,
    QBoxLayout,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from plumbstudio import providers
from plumbstudio.generator import DEFAULT_CHANNELS, generate_drafts
from plumbstudio.models import BrandProfile, BrandGuidelines, Brief, DraftItem
from plumbstudio.presets import BrandPreset, PresetManager
from plumbstudio._io import StaleFileError
from plumbstudio.queue import EditorialQueue
from plumbstudio.templates import get_starter_template, list_starter_templates
from plumbstudio.ui.briefs import STORE_ERRORS, open_brief_store
from plumbstudio.ui.undo_stack import push_snapshot

REQUIRED_FIELDS = ("product", "audience", "benefit", "cta")


def _default_max_length(channel: str) -> int:
    return 280 if channel == "Social" else 2000


class BriefWorkspaceWidget(QWidget):
    """Product brief editor, brand guidelines, and draft generation."""

    drafts_generated = Signal(int)
    sample_workspace_requested = Signal(str)
    create_brand_requested = Signal()

    def __init__(
        self,
        queue: EditorialQueue,
        parent: Optional[QWidget] = None,
        providers_path: Optional[str | Path] = None,
        undo_stack: Optional[QUndoStack] = None,
    ) -> None:
        super().__init__(parent)
        self._queue = queue
        self._providers_path = providers_path
        self._undo_stack = undo_stack or QUndoStack(self)
        self._preset_manager = PresetManager(queue.workspace_path.parent)
        self._channel_checks: Dict[str, QCheckBox] = {}
        self._max_length_spins: Dict[str, QSpinBox] = {}
        self._job: Optional[dict] = None
        self._brief_id: Optional[str] = None  # id of the brief loaded into the form
        self._brand: Optional[BrandProfile] = None  # the sidebar's brand; new briefs belong to it
        self._ai_consent: set = set()  # providers the user agreed to send briefs to, this session
        self.last_notice = ""

        self.product_input = QLineEdit()
        self.product_input.setObjectName("briefProduct")
        self.product_input.setAccessibleName("Product name")
        self.audience_input = QLineEdit()
        self.audience_input.setObjectName("briefAudience")
        self.audience_input.setAccessibleName("Target audience")
        self.benefit_input = QLineEdit()
        self.benefit_input.setObjectName("briefBenefit")
        self.benefit_input.setAccessibleName("Key product benefit")
        self.cta_input = QLineEdit()
        self.cta_input.setObjectName("briefCta")
        self.cta_input.setAccessibleName("Call to action")
        self.product_facts_input = QPlainTextEdit()
        self.product_facts_input.setPlaceholderText("One fact per line")
        self.audience_notes_input = QPlainTextEdit()
        self.editorial_guidelines_input = QPlainTextEdit()
        self.voice_input = QLineEdit()
        self.voice_input.setPlaceholderText("e.g. Practical and direct")
        self.banned_terms_input = QPlainTextEdit()
        self.banned_terms_input.setPlaceholderText("Comma or newline separated")
        for editor in (
            self.product_facts_input,
            self.audience_notes_input,
            self.editorial_guidelines_input,
            self.banned_terms_input,
        ):
            editor.setTabChangesFocus(True)
            editor.setMinimumHeight(64)
            editor.setMaximumHeight(96)

        brief_form = QFormLayout()
        brief_form.addRow("Product *", self.product_input)
        brief_form.addRow("Audience *", self.audience_input)
        brief_form.addRow("Benefit *", self.benefit_input)
        brief_form.addRow("Call to action *", self.cta_input)
        brief_form.addRow("Product facts", self.product_facts_input)
        brief_form.addRow("Audience notes", self.audience_notes_input)
        brief_group = QGroupBox("Product brief")
        brief_group.setLayout(brief_form)

        brand_form = QFormLayout()
        brand_form.addRow("Brand voice", self.voice_input)
        brand_form.addRow("Editorial guidelines", self.editorial_guidelines_input)
        brand_form.addRow("Banned terms", self.banned_terms_input)
        for channel in DEFAULT_CHANNELS:
            spin = QSpinBox()
            spin.setRange(50, 100000)
            spin.setValue(_default_max_length(channel))
            spin.setSuffix(" characters")
            spin.setObjectName(f"maxLength{channel}")
            self._max_length_spins[channel] = spin
            brand_form.addRow(f"{channel} max length", spin)
        brand_group = QGroupBox("Brand voice && guidelines")
        brand_group.setLayout(brand_form)

        channel_row = QHBoxLayout()
        for channel in DEFAULT_CHANNELS:
            check = QCheckBox(channel)
            check.setObjectName(f"channel{channel}")
            check.setChecked(channel in ("Email", "Social"))
            self._channel_checks[channel] = check
            channel_row.addWidget(check)
        channel_row.addStretch()
        channel_group = QGroupBox("Channels")
        channel_group.setLayout(channel_row)

        self.ai_toggle = QCheckBox("Use AI generation (sends the brief to the provider)")
        self.ai_toggle.setObjectName("briefAiToggle")
        self.ai_toggle.setAccessibleName("Use AI-assisted draft generation")
        self.provider_combo = QComboBox()
        self.provider_combo.setObjectName("briefProviderCombo")
        self.provider_combo.setAccessibleName("AI provider selection")
        self.refresh_providers_btn = QPushButton("Reload providers")
        self.refresh_providers_btn.setAccessibleName("Reload PlumbCenter providers")
        self.provider_hint = QLabel()
        self.provider_hint.setProperty("role", "muted")
        self.provider_hint.setWordWrap(True)
        ai_row = QHBoxLayout()
        ai_row.addWidget(self.provider_combo, 1)
        ai_row.addWidget(self.refresh_providers_btn)
        ai_row.addStretch()
        ai_group = QGroupBox("Generation")
        ai_layout = QVBoxLayout(ai_group)
        ai_layout.addWidget(self.ai_toggle)
        ai_layout.addLayout(ai_row)
        ai_layout.addWidget(self.provider_hint)

        self.load_btn = QPushButton("Load JSON…")
        self.save_btn = QPushButton("Save JSON…")
        self.generate_btn = QPushButton("Generate drafts")
        self.generate_btn.setProperty("variant", "primary")
        self.generate_btn.setObjectName("briefGenerateBtn")
        self.generate_btn.setAccessibleName("Generate channel drafts")
        self.generate_btn.setShortcut("Ctrl+Return")

        self.load_btn.clicked.connect(self._load_json_dialog)
        self.save_btn.clicked.connect(self._save_json_dialog)
        self.generate_btn.clicked.connect(self._on_generate)
        self.ai_toggle.toggled.connect(self._update_provider_state)
        self.refresh_providers_btn.clicked.connect(
            lambda _checked=False: self.refresh_providers()
        )

        actions = QHBoxLayout()
        actions.setContentsMargins(12, 0, 12, 8)
        actions.addWidget(self.load_btn)
        actions.addWidget(self.save_btn)
        actions.addStretch()
        self.generate_spinner = Spinner()
        actions.addWidget(self.generate_spinner)
        actions.addWidget(self.generate_btn)

        columns = self._columns = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        columns.addWidget(brief_group, 1)
        columns.addWidget(brand_group, 1)

        self.starter_combo = QComboBox()
        self.starter_combo.setObjectName("briefStarterCombo")
        self.starter_combo.setAccessibleName("Starter brief templates")
        for tpl in list_starter_templates():
            self.starter_combo.addItem(tpl["title"], tpl["id"])
        self.load_template_btn = QPushButton("Load template")
        self.load_template_btn.setObjectName("briefLoadTemplateBtn")
        self.load_template_btn.setAccessibleName("Load selected starter template")
        self.load_sample_btn = QPushButton("Load sample workspace")
        self.load_sample_btn.setObjectName("briefLoadSampleBtn")
        self.load_sample_btn.setAccessibleName("Populate workspace with sample drafts")
        self.load_template_btn.clicked.connect(
            lambda _checked=False: self.apply_starter_template()
        )
        self.load_sample_btn.clicked.connect(
            lambda _checked=False: self.sample_workspace_requested.emit(
                str(self.starter_combo.currentData() or "field-notes-demo")
            )
        )
        starter_row = QHBoxLayout()
        starter_row.addWidget(QLabel("Starter template"))
        starter_row.addWidget(self.starter_combo, 1)
        starter_row.addWidget(self.load_template_btn)
        starter_row.addWidget(self.load_sample_btn)
        starter_group = QGroupBox("Quick start")
        starter_group.setLayout(starter_row)

        self.preset_combo = QComboBox()
        self.preset_combo.setObjectName("briefPresetCombo")
        self.preset_combo.setAccessibleName("Brand voice and channel presets")
        self.apply_preset_btn = QPushButton("Apply preset")
        self.apply_preset_btn.setObjectName("briefApplyPresetBtn")
        self.save_preset_btn = QPushButton("Save preset")
        self.import_presets_btn = QPushButton("Import presets…")
        self.export_presets_btn = QPushButton("Export presets…")
        self.apply_preset_btn.clicked.connect(
            lambda _checked=False: self.apply_preset()
        )
        self.save_preset_btn.clicked.connect(
            lambda _checked=False: self.save_current_as_preset()
        )
        self.import_presets_btn.clicked.connect(self._import_presets_dialog)
        self.export_presets_btn.clicked.connect(self._export_presets_dialog)
        preset_main = QHBoxLayout()
        preset_main.addWidget(QLabel("Preset"))
        preset_main.addWidget(self.preset_combo, 1)
        preset_main.addWidget(self.apply_preset_btn)
        preset_main.addWidget(self.save_preset_btn)
        preset_files = QHBoxLayout()
        preset_files.addStretch()
        preset_files.addWidget(self.import_presets_btn)
        preset_files.addWidget(self.export_presets_btn)
        preset_row = self._preset_rows = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        preset_row.addLayout(preset_main, 1)
        preset_row.addLayout(preset_files)
        preset_group = QGroupBox("Brand voice && channel presets")
        preset_group.setLayout(preset_row)
        self.preset_banner = Banner("warning", parent=self)
        self.preset_banner.setObjectName("presetWarningBanner")
        self.preset_banner.hide()
        self.refresh_presets()

        # First run / empty workspace: the brand comes first.
        self.brand_card = QGroupBox("Start here")
        self.brand_card.setObjectName("createBrandCard")
        brand_card_text = QLabel(
            "Create your brand first: company name, website, products, tone, editorial guidelines, "
            "banned terms and default channels. Every brief and draft then belongs to it."
        )
        brand_card_text.setWordWrap(True)
        self.create_brand_btn = QPushButton("Create your brand")
        self.create_brand_btn.setObjectName("createBrandBtn")
        self.create_brand_btn.setProperty("variant", "primary")
        self.create_brand_btn.clicked.connect(lambda _checked=False: self.create_brand_requested.emit())
        brand_card_row = QHBoxLayout(self.brand_card)
        brand_card_row.addWidget(brand_card_text, 1)
        brand_card_row.addWidget(self.create_brand_btn)

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.addWidget(self.brand_card)
        content_layout.addWidget(starter_group)
        content_layout.addWidget(preset_group)
        generate_row = self._generate_row = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        generate_row.addWidget(channel_group, 1)
        generate_row.addWidget(ai_group, 2)
        content_layout.addLayout(columns)
        content_layout.addLayout(generate_row)
        content_layout.addStretch()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(content)

        layout = QVBoxLayout(self)
        layout.addWidget(self.preset_banner)
        layout.addWidget(scroll, 1)
        layout.addLayout(actions)

        self._poll = QTimer(self)
        self._poll.setInterval(50)
        self._poll.timeout.connect(self._poll_job)

        self.refresh_providers()
        self._apply_saved_brand()
        # Size combos by a short minimum, not their longest item, so the page fits a 900 px window.
        for combo in self.findChildren(QComboBox):
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(12)

    COMPACT_BELOW = 820  # px of page width

    def set_compact(self, compact: bool) -> None:
        """Stack the side-by-side groups when the page is narrow, so it fits a 900 px window."""
        direction = QBoxLayout.Direction.TopToBottom if compact else QBoxLayout.Direction.LeftToRight
        for row in (self._columns, self._preset_rows, self._generate_row):
            row.setDirection(direction)

    def set_queue(self, queue: EditorialQueue) -> None:
        self._queue = queue
        self._preset_manager = PresetManager(queue.workspace_path.parent)
        self.refresh_presets()
        self._apply_saved_brand()

    def refresh_presets(self) -> int:
        """Reload reusable brand voice & channel presets into the combo box."""
        current = self.preset_combo.currentData()
        self.preset_combo.blockSignals(True)
        self.preset_combo.clear()
        presets = self._preset_manager.list_presets()
        for preset in presets:
            self.preset_combo.addItem(preset.name, preset.preset_id)
        idx = self.preset_combo.findData(current) if current else -1
        if idx >= 0:
            self.preset_combo.setCurrentIndex(idx)
        self.preset_combo.blockSignals(False)
        self.preset_combo.setToolTip(self.preset_warning)
        if self.preset_warning:
            self.preset_banner.show_message("warning", self.preset_warning)
        else:
            self.preset_banner.hide()
        return len(presets)

    @property
    def preset_warning(self) -> str:
        """Non-empty when presets.json was damaged and the built-ins are shown instead."""
        return self._preset_manager.load_warning

    def apply_preset(self, preset_id: Optional[str] = None) -> bool:
        """Apply a reusable brand voice & channel preset with Undo/Redo support."""
        pid = preset_id or str(self.preset_combo.currentData() or "")
        preset = self._preset_manager.get_preset(pid)
        if preset is None:
            return False
        before = self.snapshot_state()
        self._apply_brand(preset.brand)
        for channel, cb in self._channel_checks.items():
            cb.setChecked(channel in preset.channels)
        self.record_brief_change(before, f"Apply preset: {preset.name}")
        return True

    def save_current_as_preset(self, name: Optional[str] = None) -> BrandPreset:
        """Save current brand voice, guidelines, and channel selection as a reusable preset."""
        brief = self.build_brief()
        preset_name = (name or brief.brand.voice or brief.product or "Custom Preset").strip()
        preset = BrandPreset(
            name=preset_name,
            description=brief.editorial_guidelines[:120],
            brand=brief.brand,
            channels=self.selected_channels() or ["Email", "Social"],
        )
        self._preset_manager.save_preset(preset)
        self.refresh_presets()
        idx = self.preset_combo.findData(preset.preset_id)
        if idx >= 0:
            self.preset_combo.setCurrentIndex(idx)
        return preset

    def export_presets_to(self, path: str | Path) -> Path:
        return self._preset_manager.export_json(path)

    def import_presets_from(self, path: str | Path) -> int:
        count = self._preset_manager.import_json(path)
        self.refresh_presets()
        return count

    def _import_presets_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Import presets", "", "JSON Files (*.json)"
        )
        if path:
            try:
                self.import_presets_from(path)
            except (OSError, ValueError) as exc:
                QMessageBox.warning(self, "Import presets failed", str(exc))

    def _export_presets_dialog(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Export presets", "presets.json", "JSON Files (*.json)"
        )
        if path:
            try:
                self.export_presets_to(path)
            except OSError as exc:
                QMessageBox.warning(self, "Export presets failed", str(exc))

    # -- providers ---------------------------------------------------------

    def refresh_providers(self) -> None:
        path = self._providers_path
        entries = []
        default = None
        try:
            for provider_id in providers.list_providers(path):
                entries.append(providers.get_provider(provider_id, path))
            default = providers.get_provider(None, path)
        except Exception:  # a malformed providers.json must not block the app
            entries = []
        self.provider_combo.clear()
        for provider in entries:
            detail = provider.default_model or provider.type
            self.provider_combo.addItem(f"{provider.id} · {detail}", provider.id)
        if not entries:
            self.provider_combo.addItem("No providers configured", None)
        index = self.provider_combo.findData(default.id) if default else 0
        self.provider_combo.setCurrentIndex(max(index, 0))
        self._update_provider_state()

    def _update_provider_state(self, *_args) -> None:
        enabled = self.ai_toggle.isChecked()
        configured = self.provider_combo.currentData() is not None
        self.provider_combo.setEnabled(enabled and configured)
        if not enabled:
            text = (
                "Offline: drafts are built from your brief by the built-in templates. "
                "Nothing leaves this computer."
            )
        else:
            status = self._ai_status()
            if status.ready:
                text = (
                    "You will be asked before the brief is sent to the selected provider. "
                    "If a request fails, that channel uses the local template."
                )
            else:  # say exactly what is missing; generating still works offline
                text = f"AI not ready: {status.reason}. {status.fix} Until then, local templates are used."
        self.provider_hint.setText(text)

    def _ai_status(self) -> "providers.AIStatus":
        return providers.ai_status(self.provider_combo.currentData(), self._providers_path)

    # -- brief <-> form ----------------------------------------------------

    def build_brief(self) -> Brief:
        facts = [
            line.strip()
            for line in self.product_facts_input.toPlainText().splitlines()
            if line.strip()
        ]
        banned_raw = self.banned_terms_input.toPlainText().replace(",", "\n")
        banned = [t.strip() for t in banned_raw.splitlines() if t.strip()]
        guidelines = self.editorial_guidelines_input.toPlainText().strip()
        brand = BrandGuidelines(
            voice=self.voice_input.text().strip(),
            editorial_guidelines=guidelines,
            banned_terms=banned,
            channel_max_lengths={
                ch: spin.value() for ch, spin in self._max_length_spins.items()
            },
        )
        brief = Brief(
            product=self.product_input.text().strip(),
            audience=self.audience_input.text().strip(),
            benefit=self.benefit_input.text().strip(),
            cta=self.cta_input.text().strip(),
            product_facts=facts,
            audience_notes=self.audience_notes_input.toPlainText().strip(),
            editorial_guidelines=guidelines,
            brand=brand,
        )
        brief.brand_id = self._brand.brand_id if self._brand else ""
        # Keep a loaded brief's id, so Generate after an edit updates that brief, not a copy.
        if self._brief_id:
            brief.brief_id = self._brief_id
        return brief

    def load_from_dict(self, data: dict) -> None:
        if not isinstance(data, dict):
            raise ValueError("A brief file must contain a JSON object.")
        brand = data.get("brand")
        if brand is not None and not isinstance(brand, dict):
            raise ValueError("'brand' must be a JSON object.")
        self._apply_brief(Brief.from_dict(dict(data)))

    def load_from_path(self, path: str | Path) -> None:
        with open(path, encoding="utf-8-sig") as handle:
            data = json.load(handle)
        self.load_from_dict(data)

    def save_to_path(self, path: str | Path) -> None:
        with open(Path(path), "w", encoding="utf-8") as handle:
            json.dump(self.build_brief().to_dict(), handle, indent=2)

    def _apply_brief(self, brief: Brief) -> None:
        self._brief_id = brief.brief_id
        self.product_input.setText(brief.product)
        self.audience_input.setText(brief.audience)
        self.benefit_input.setText(brief.benefit)
        self.cta_input.setText(brief.cta)
        self.product_facts_input.setPlainText("\n".join(brief.product_facts))
        self.audience_notes_input.setPlainText(brief.audience_notes)
        # A brief file without brand settings must not inherit the previous ones.
        self._apply_brand(brief.brand or BrandGuidelines())
        if brief.editorial_guidelines:
            self.editorial_guidelines_input.setPlainText(brief.editorial_guidelines)

    def _apply_brand(self, brand: BrandGuidelines) -> None:
        self.voice_input.setText(brand.voice)
        self.editorial_guidelines_input.setPlainText(brand.editorial_guidelines)
        self.banned_terms_input.setPlainText("\n".join(brand.banned_terms))
        for channel, spin in self._max_length_spins.items():
            spin.setValue(
                brand.channel_max_lengths.get(channel, _default_max_length(channel))
            )

    @property
    def brand(self) -> Optional[BrandProfile]:
        return self._brand

    def set_brand(self, brand: Optional[BrandProfile]) -> None:
        """Select the brand new briefs belong to: its rules and default channels fill the form."""
        self._brand = brand
        self.brand_card.setVisible(brand is None)
        if brand is None:
            return
        self._apply_brand(brand.guidelines())
        if brand.default_channels:
            for channel, check in self._channel_checks.items():
                check.setChecked(channel in brand.default_channels)

    def _apply_saved_brand(self) -> None:
        try:
            brand = open_brief_store(self._queue).load_brand()
        except STORE_ERRORS:
            return
        self._apply_brand(brand if brand is not None else BrandGuidelines())

    def _load_json_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Load brief", "", "JSON Files (*.json)"
        )
        if path:
            try:
                self.load_from_path(path)
            except (OSError, TypeError, ValueError, AttributeError) as exc:
                QMessageBox.warning(self, "Load failed", str(exc))

    def _save_json_dialog(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Save brief", "brief.json", "JSON Files (*.json)"
        )
        if path:
            try:
                self.save_to_path(path)
            except OSError as exc:
                QMessageBox.warning(self, "Save failed", str(exc))

    def snapshot_state(self) -> dict:
        """Capture current brief & brand form state for undo/redo."""
        return self.build_brief().to_dict()

    def restore_state(self, state: dict) -> None:
        """Restore a captured brief & brand form snapshot."""
        self.load_from_dict(state)

    def record_brief_change(self, before: dict, description: str = "Edit brief") -> bool:
        """Push a reversible brief edit onto the shared QUndoStack."""
        return push_snapshot(
            self._undo_stack,
            description,
            before,
            self.snapshot_state(),
            self.restore_state,
        )

    def apply_starter_template(self, template_id: Optional[str] = None) -> bool:
        """Load a built-in starter template with Undo/Redo support."""
        tid = template_id or str(self.starter_combo.currentData() or "field-notes-demo")
        tpl = get_starter_template(tid)
        if not tpl:
            return False
        before = self.snapshot_state()
        self.load_from_dict(tpl["brief"])
        self.record_brief_change(before, f"Load template: {tpl['title']}")
        return True

    def select_provider(self, name: str) -> bool:
        """Select a configured PlumbCenter provider by name if available."""
        idx = self.provider_combo.findData(name)
        if idx >= 0:
            self.provider_combo.setCurrentIndex(idx)
            return True
        return False

    # -- generation --------------------------------------------------------

    def selected_channels(self) -> List[str]:
        return [ch for ch, cb in self._channel_checks.items() if cb.isChecked()]

    @property
    def is_generating(self) -> bool:
        return self._job is not None

    def _on_generate(self) -> None:
        if self.is_generating:
            return
        brief = self.build_brief()
        missing = [name for name in REQUIRED_FIELDS if not getattr(brief, name)]
        if missing:
            QMessageBox.warning(
                self,
                "Incomplete brief",
                f"Missing required fields: {', '.join(missing)}",
            )
            return
        channels = self.selected_channels()
        if not channels:
            QMessageBox.warning(self, "No channels", "Select at least one channel.")
            return

        job = {"brief": brief, "queue": self._queue, "ai": self.ai_toggle.isChecked()}
        provider = self.provider_combo.currentData()
        job["provider"] = provider
        status = self._ai_status() if job["ai"] else None
        if not (status and status.ready):
            if status is not None:  # AI asked for but not set up: no consent prompt, templates
                job["failures"] = {c: status.reason for c in channels}
            job["drafts"] = generate_drafts(brief, channels=channels)
            self._finish(job)
            return
        if not self._confirm_ai_send(provider):
            return

        # Provider calls can take many seconds per channel: keep the UI live.
        providers_path = self._providers_path

        job["failures"] = {}

        def work() -> None:
            try:
                job["drafts"] = generate_drafts(
                    brief,
                    channels=channels,
                    use_ai=True,
                    provider_name=provider,
                    providers_path=providers_path,
                    ai_failures=job["failures"],
                )
            except Exception as exc:  # any provider failure falls back to templates
                job["failures"] = {c: f"unexpected error ({type(exc).__name__})" for c in channels}
                job["drafts"] = generate_drafts(brief, channels=channels)

        job["thread"] = threading.Thread(target=work, daemon=True)
        self._job = job
        self.generate_btn.setEnabled(False)
        self.generate_btn.setText("Generating…")
        self.generate_spinner.start()
        job["thread"].start()
        self._poll.start()

    def _confirm_ai_send(self, provider_id: str) -> bool:
        """Ask once per provider and session before any brief text leaves the machine."""
        if provider_id in self._ai_consent:
            return True
        try:
            config = providers.get_provider(provider_id, self._providers_path)
        except Exception:
            config = None
        host = urlsplit(config.base_url).hostname if config and config.base_url else None
        answer = QMessageBox.question(
            self,
            "Send brief to AI provider?",
            f"Generate with {provider_id}?\n\n"
            f"The product brief, product facts, audience notes, brand voice, editorial "
            f"guidelines and banned terms will be sent to {host or 'the provider'}.\n"
            "Nothing else is sent, and the API key is never stored by PlumbStudio.\n\n"
            "Choose No to stay offline (untick 'Use AI generation' to use the built-in templates).",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return False
        self._ai_consent.add(provider_id)
        return True

    def _poll_job(self) -> None:
        job = self._job
        if job is None or job["thread"].is_alive():
            return
        self._poll.stop()
        self._job = None
        self.generate_btn.setEnabled(True)
        self.generate_btn.setText("Generate drafts")
        self.generate_spinner.stop()
        if "drafts" not in job:
            QMessageBox.warning(self, "Generation failed", "No drafts were produced.")
            return
        self._finish(job)

    @staticmethod
    def _label_ai_drafts(drafts: List[DraftItem], provider: Optional[str], failures: dict) -> None:
        """Credit the drafts the provider wrote; ``failures`` lists the template fallbacks."""
        for draft in drafts:
            if provider is not None and draft.channel not in failures:
                revision = draft.revisions[0]
                revision.author = f"ai:{provider}"
                revision.note = f"Initial draft generated via {provider}"

    def _finish(self, job: dict) -> None:
        """Save the brief and enqueue drafts into the workspace that asked."""
        drafts: List[DraftItem] = job["drafts"]
        notices = []
        if job["ai"]:
            failures = job.get("failures") or {}
            self._label_ai_drafts(drafts, job["provider"], failures)
            for reason in dict.fromkeys(failures.values()):
                channels = [c for c, r in failures.items() if r == reason]
                notices.append(f"AI unavailable for {', '.join(channels)} ({reason}): local template used.")
        queue = job["queue"]
        # A workspace reopened mid-generation has a newer queue for the same file.
        if (
            queue is not self._queue
            and queue.workspace_path == self._queue.workspace_path
        ):
            queue = self._queue
        elif queue is not self._queue:
            queue = EditorialQueue(str(queue.workspace_path))
            notices.append(f"Saved to {queue.workspace_path}.")
        try:
            store = open_brief_store(queue)
            store.save_brief(job["brief"])
            store.save_brand(job["brief"].brand)
        except STORE_ERRORS:
            notices.append(
                "Brief could not be saved: later revisions get basic checks only."
            )
        try:
            try:
                queue.enqueue(drafts)
            except StaleFileError:
                # Another program saved the workspace meanwhile: take its changes, then add ours.
                queue.load()
                queue.enqueue(drafts)
                notices.append("The workspace changed on disk while drafts were generating; its changes were kept.")
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Save failed", f"{exc}\n\nThe generated drafts were not saved.")
            return
        self.last_notice = " ".join(notices)
        self.drafts_generated.emit(len(drafts))
