"""Draft review and revision workspace."""

from __future__ import annotations

from typing import List, Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QSyntaxHighlighter, QTextCharFormat, QUndoStack
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from plumbstudio.generator import run_guideline_checks
from plumbstudio.models import DraftItem, GuidelineCheck
from plumbstudio.queue import EditorialQueue
from plumbstudio.readability import analyze_text
from plumbstudio.ui.briefs import find_brief
from plumbstudio.ui.theme import status_pill_colors
from plumbstudio.ui.undo_stack import push_snapshot

STATUSES = (
    "awaiting_review",
    "changes_requested",
    "approved",
    "scheduled",
    "delivered",
)


def status_label(status: str) -> str:
    return status.replace("_", " ").capitalize()


class DiffHighlighter(QSyntaxHighlighter):
    """Colour added and removed lines in a unified diff."""

    def __init__(self, document, mode: str = "dark") -> None:
        super().__init__(document)
        self.mode = mode

    def highlightBlock(self, text: str) -> None:  # noqa: N802 (Qt naming)
        colors = status_pill_colors(self.mode)  # type: ignore[arg-type]
        if text.startswith(("+++", "---", "@@")):
            key = "neutral"
        elif text.startswith("+"):
            key = "pass"
        elif text.startswith("-"):
            key = "fail"
        else:
            return
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(colors[f"{key}_fg"]))
        fmt.setBackground(QColor(colors[f"{key}_bg"]))
        self.setFormat(0, len(text), fmt)


class DraftComposerWidget(QWidget):
    """Filtered queue, editor, revisions, compliance, and review actions."""

    draft_updated = Signal(str)
    load_sample_requested = Signal()
    go_to_brief_requested = Signal()

    def __init__(
        self,
        queue: EditorialQueue,
        theme_mode: str = "dark",
        parent: Optional[QWidget] = None,
        undo_stack: Optional[QUndoStack] = None,
    ) -> None:
        super().__init__(parent)
        self._queue = queue
        self._theme_mode = theme_mode
        self._undo_stack = undo_stack or QUndoStack(self)
        self._current_draft_id: Optional[str] = None
        self._loaded = ("", "")  # (subject, body) as last loaded from the queue

        self.status_filter = QComboBox()
        self.status_filter.setObjectName("draftStatusFilter")
        self.status_filter.addItem("All statuses", "")
        for status in STATUSES:
            self.status_filter.addItem(status_label(status), status)

        self.channel_filter = QComboBox()
        self.channel_filter.setObjectName("draftChannelFilter")
        self.channel_filter.addItem("All channels", "")

        self.draft_list = QListWidget()
        self.draft_list.setObjectName("draftList")
        self.draft_list.setTextElideMode(Qt.ElideRight)
        self.draft_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.empty_label = QLabel()
        self.empty_label.setObjectName("mutedLabel")
        self.empty_label.setWordWrap(True)

        self.subject_input = QLineEdit()
        self.subject_input.setObjectName("draftSubject")
        self.body_input = QTextEdit()
        self.body_input.setObjectName("draftBody")
        self.body_input.setAcceptRichText(False)
        self.body_input.setTabChangesFocus(True)
        self.length_label = QLabel()
        self.length_label.setObjectName("mutedLabel")
        self.author_input = QLineEdit()
        self.author_input.setObjectName("draftAuthor")
        self.author_input.setPlaceholderText("Your name (recorded on actions)")
        self.note_input = QLineEdit()
        self.note_input.setObjectName("draftNote")
        self.note_input.setPlaceholderText("Revision note or requested change")
        self.review_log = QLabel()
        self.review_log.setObjectName("mutedLabel")
        self.review_log.setWordWrap(True)
        self.review_log.setTextFormat(Qt.PlainText)

        self.save_revision_btn = QPushButton("Save Revision")
        self.save_revision_btn.setObjectName("secondaryButton")
        self.save_revision_btn.setShortcut("Ctrl+S")
        self.approve_btn = QPushButton("Approve")
        self.approve_btn.setObjectName("draftApproveBtn")
        self.request_changes_btn = QPushButton("Request Changes")
        self.request_changes_btn.setObjectName("secondaryButton")

        self.revision_list = QListWidget()
        self.revision_list.setObjectName("draftRevisionList")
        self.revision_list.setMaximumHeight(110)
        self.diff_view = QPlainTextEdit()
        self.diff_view.setReadOnly(True)
        self.diff_view.setObjectName("draftDiffView")
        self.stats_label = QLabel()
        self.stats_label.setObjectName("draftReadabilityStats")
        self.stats_label.setAccessibleName("Revision word count and readability statistics")
        self.stats_label.setWordWrap(True)
        self._highlighter = DiffHighlighter(self.diff_view.document(), theme_mode)
        self.compliance_title = QLabel()
        self.compliance_title.setWordWrap(True)
        self.compliance_list = QListWidget()
        self.compliance_list.setObjectName("draftComplianceList")
        self.compliance_list.setWordWrap(True)

        # Queue column
        queue_panel = QWidget()
        queue_layout = QVBoxLayout(queue_panel)
        filters = QFormLayout()
        filters.addRow("Status", self.status_filter)
        filters.addRow("Channel", self.channel_filter)
        queue_layout.addLayout(filters)
        self.empty_state_panel = QWidget()
        self.empty_state_panel.setObjectName("draftEmptyStatePanel")
        empty_actions = QVBoxLayout(self.empty_state_panel)
        empty_actions.setContentsMargins(0, 6, 0, 0)
        self.empty_load_sample_btn = QPushButton("Load Sample Workspace")
        self.empty_load_sample_btn.setObjectName("emptyLoadSampleBtn")
        self.empty_load_sample_btn.setAccessibleName("Load sample workspace drafts")
        self.empty_new_brief_btn = QPushButton("Go to Brief & Brand")
        self.empty_new_brief_btn.setObjectName("secondaryButton")
        self.empty_new_brief_btn.setAccessibleName("Go to Brief and Brand editor")
        self.empty_load_sample_btn.clicked.connect(
            lambda _checked=False: self.load_sample_requested.emit()
        )
        self.empty_new_brief_btn.clicked.connect(
            lambda _checked=False: self.go_to_brief_requested.emit()
        )
        empty_actions.addWidget(self.empty_load_sample_btn)
        empty_actions.addWidget(self.empty_new_brief_btn)

        queue_layout.addWidget(self.draft_list, 1)
        queue_layout.addWidget(self.empty_label)
        queue_layout.addWidget(self.empty_state_panel)

        # Editor column
        editor_page = QWidget()
        editor_layout = QVBoxLayout(editor_page)
        editor_layout.addWidget(QLabel("Subject"))
        editor_layout.addWidget(self.subject_input)
        editor_layout.addWidget(QLabel("Body"))
        editor_layout.addWidget(self.body_input, 1)
        editor_layout.addWidget(self.length_label)
        identity = QFormLayout()
        identity.addRow("Your name", self.author_input)
        identity.addRow("Note", self.note_input)
        editor_layout.addLayout(identity)
        editor_layout.addWidget(self.review_log)
        action_row = QHBoxLayout()
        action_row.addWidget(self.save_revision_btn)
        action_row.addStretch()
        action_row.addWidget(self.request_changes_btn)
        action_row.addWidget(self.approve_btn)
        editor_layout.addLayout(action_row)

        compare_page = QScrollArea()
        compare_page.setWidgetResizable(True)
        compare_body = QWidget()
        self.compare_layout = QHBoxLayout(compare_body)
        compare_page.setWidget(compare_body)

        self.tabs = QTabWidget()
        self.tabs.addTab(editor_page, "Editor")
        self.tabs.addTab(compare_page, "Channels side by side")

        # Review column
        rev_box = QGroupBox("Revision diff")
        rev_layout = QVBoxLayout(rev_box)
        rev_layout.addWidget(self.revision_list)
        rev_layout.addWidget(self.diff_view, 1)
        rev_layout.addWidget(self.stats_label)
        compliance_box = QGroupBox("Guideline compliance")
        compliance_layout = QVBoxLayout(compliance_box)
        compliance_layout.addWidget(self.compliance_title)
        compliance_layout.addWidget(self.compliance_list)
        review_split = QSplitter(Qt.Vertical)
        review_split.setObjectName("draftReviewSplitter")
        review_split.addWidget(rev_box)
        review_split.addWidget(compliance_box)
        review_split.setStretchFactor(0, 3)
        review_split.setStretchFactor(1, 2)
        self.review_splitter = review_split

        split = QSplitter(Qt.Horizontal)
        split.setObjectName("draftMainSplitter")
        split.addWidget(queue_panel)
        split.addWidget(self.tabs)
        split.addWidget(review_split)
        split.setChildrenCollapsible(False)
        split.setSizes([260, 440, 360])
        split.setStretchFactor(1, 2)
        split.setStretchFactor(2, 1)
        self.main_splitter = split

        layout = QVBoxLayout(self)
        layout.addWidget(split)

        self.status_filter.currentIndexChanged.connect(
            lambda _index: self.refresh_queue_list()
        )
        self.channel_filter.currentIndexChanged.connect(
            lambda _index: self.refresh_queue_list()
        )
        self.draft_list.currentItemChanged.connect(self._on_draft_selected)
        self.revision_list.currentRowChanged.connect(self._on_revision_selected)
        self.subject_input.textChanged.connect(lambda _text: self._on_edited())
        self.body_input.textChanged.connect(self._on_edited)
        self.save_revision_btn.clicked.connect(self._save_revision)
        self.approve_btn.clicked.connect(self._approve)
        self.request_changes_btn.clicked.connect(self._request_changes)

        self._clear_editor()
        self.refresh_channel_filter()
        self.refresh_queue_list()

    # -- public API --------------------------------------------------------

    def set_queue(self, queue: EditorialQueue) -> None:
        self._queue = queue
        self._clear_editor()
        self.refresh_channel_filter()
        self.refresh_queue_list()

    def set_theme_mode(self, mode: str) -> None:
        self._theme_mode = mode
        self._highlighter.mode = mode
        self._highlighter.rehighlight()
        if self.is_dirty():
            self._show_live_checks()
        else:
            self._on_revision_selected(self.revision_list.currentRow())

    def current_draft_id(self) -> Optional[str]:
        return self._current_draft_id

    def current_diff_text(self) -> str:
        return self.diff_view.toPlainText()

    def is_dirty(self) -> bool:
        return bool(self._current_draft_id) and self._editor_text() != self._loaded

    def snapshot_editor_state(self) -> dict:
        """Capture current draft editor subject/body/note for undo/redo."""
        return {
            "draft_id": self._current_draft_id,
            "subject": self.subject_input.text(),
            "body": self.body_input.toPlainText(),
            "note": self.note_input.text(),
        }

    def restore_editor_state(self, state: dict) -> None:
        """Restore a captured draft editor snapshot."""
        target_id = state.get("draft_id")
        if target_id and target_id != self._current_draft_id:
            self.select_draft(target_id)
        self.subject_input.setText(str(state.get("subject", "")))
        self.body_input.setPlainText(str(state.get("body", "")))
        self.note_input.setText(str(state.get("note", "")))

    def record_draft_edit(self, before: dict, description: str = "Edit draft") -> bool:
        """Push a reversible draft edit onto the shared QUndoStack."""
        return push_snapshot(
            self._undo_stack,
            description,
            before,
            self.snapshot_editor_state(),
            self.restore_editor_state,
        )

    def confirm_discard(self) -> bool:
        """True when there is nothing to lose, or the user agrees to lose it."""
        if not self.is_dirty():
            return True
        answer = QMessageBox.question(
            self,
            "Unsaved edits",
            "Discard the unsaved changes to this draft?",
            QMessageBox.Discard | QMessageBox.Cancel,
            QMessageBox.Cancel,
        )
        if answer != QMessageBox.Discard:
            return False
        self._load_draft(self._selected_draft())
        return True

    def refresh_channel_filter(self) -> None:
        current = self.channel_filter.currentData()
        self.channel_filter.blockSignals(True)
        self.channel_filter.clear()
        self.channel_filter.addItem("All channels", "")
        for channel in sorted({d.channel for d in self._queue.list_drafts()}):
            self.channel_filter.addItem(channel, channel)
        idx = self.channel_filter.findData(current)
        if idx >= 0:
            self.channel_filter.setCurrentIndex(idx)
        self.channel_filter.blockSignals(False)

    def refresh_queue_list(self) -> None:
        """Rebuild the list, keeping the selection and any unsaved edits."""
        status = self.status_filter.currentData() or None
        channel = self.channel_filter.currentData() or None
        drafts = self._queue.list_drafts(status=status, channel=channel)
        dirty = self.is_dirty()
        selected = None
        self.draft_list.blockSignals(True)
        self.draft_list.clear()
        for draft in drafts:
            rev = draft.latest_revision
            preview = (rev.subject or rev.body) if rev else ""
            preview = " ".join(preview.split())[:48]
            item = QListWidgetItem(
                f"{draft.channel} · {status_label(draft.status)}\n{preview}"
            )
            item.setData(Qt.UserRole, draft.draft_id)
            item.setToolTip(f"Draft {draft.draft_id}")
            self.draft_list.addItem(item)
            if draft.draft_id == self._current_draft_id:
                selected = item
        if selected is not None:
            self.draft_list.setCurrentItem(selected)
        else:
            self.draft_list.setCurrentRow(-1)
        self.draft_list.blockSignals(False)
        self.empty_state_panel.setVisible(len(self._queue.list_drafts()) == 0)

        if not self._queue.list_drafts():
            self.empty_label.setText("No drafts yet. Generate some from Brief & Brand.")
        elif not drafts:
            self.empty_label.setText("No drafts match these filters.")
        else:
            self.empty_label.setText("")

        if not dirty:
            if selected is not None:
                self._load_draft(self._selected_draft())
            else:
                self._clear_editor()

    def select_draft(self, draft_id: str) -> None:
        for row in range(self.draft_list.count()):
            if self.draft_list.item(row).data(Qt.UserRole) == draft_id:
                self.draft_list.setCurrentRow(row)
                return

    # -- editor state ------------------------------------------------------

    def _selected_draft(self) -> Optional[DraftItem]:
        if not self._current_draft_id:
            return None
        return self._queue.get_draft(self._current_draft_id)

    def _editor_text(self):
        return (self.subject_input.text(), self.body_input.toPlainText())

    def _on_draft_selected(self, current: Optional[QListWidgetItem], _previous) -> None:
        target = current.data(Qt.UserRole) if current else None
        if target == self._current_draft_id:
            return
        if not self.confirm_discard():
            # Restore the selection after Qt finishes processing the click.
            QTimer.singleShot(0, self.refresh_queue_list)
            return
        self.note_input.clear()
        self._load_draft(self._queue.get_draft(target) if target else None)

    def _clear_editor(self) -> None:
        self.note_input.clear()
        self._load_draft(None)

    def _load_draft(self, draft: Optional[DraftItem]) -> None:
        rev = draft.latest_revision if draft else None
        self._current_draft_id = draft.draft_id if rev else None
        editors = (self.subject_input, self.body_input)
        for widget in editors:
            widget.blockSignals(True)
        self.subject_input.setText((rev.subject or "") if rev else "")
        self.body_input.setPlainText(rev.body if rev else "")
        for widget in editors:
            widget.blockSignals(False)
            widget.setEnabled(rev is not None)
        self._loaded = self._editor_text()
        self.review_log.setText(
            "\n".join(
                f"{note.author} · {status_label(note.action)} on v{note.revision}"
                + (f": {note.note}" if note.note else "")
                for note in draft.review_notes[-3:]
            )
            if rev
            else ""
        )
        self._populate_revisions(draft if rev else None)
        self._populate_compare(draft if rev else None)
        self._update_actions()

    def _on_edited(self) -> None:
        self._update_actions()
        if self.is_dirty():
            self._show_live_checks()
        else:
            self._on_revision_selected(self.revision_list.currentRow())

    def _update_actions(self) -> None:
        draft = self._selected_draft()
        dirty = self.is_dirty()
        has_body = bool(self.body_input.toPlainText().strip())
        self.save_revision_btn.setEnabled(dirty and has_body)
        # Approval applies to the saved revision, never to unsaved text.
        self.approve_btn.setEnabled(
            draft is not None
            and not dirty
            and draft.status in ("awaiting_review", "changes_requested")
        )
        self.approve_btn.setToolTip(
            "Save the revision before approving." if dirty else ""
        )
        self.request_changes_btn.setEnabled(
            draft is not None and not dirty and draft.status != "delivered"
        )
        if draft is None:
            self.length_label.setText("")
            return
        combined = f"{self.subject_input.text()} {self.body_input.toPlainText()}"
        text = f"{len(combined.strip())} characters"
        if dirty:
            text += " · unsaved changes"
        self.length_label.setText(text)

    # -- revisions, compare, compliance ------------------------------------

    def _populate_revisions(self, draft: Optional[DraftItem]) -> None:
        self.revision_list.blockSignals(True)
        self.revision_list.clear()
        if draft:
            for rev in draft.revisions:
                approved = " · approved" if rev.version == draft.approved_revision else ""
                item = QListWidgetItem(f"v{rev.version} — {rev.author}{approved}")
                item.setToolTip(rev.note)
                self.revision_list.addItem(item)
            self.revision_list.setCurrentRow(len(draft.revisions) - 1)
        self.revision_list.blockSignals(False)
        self._on_revision_selected(self.revision_list.currentRow())

    def _on_revision_selected(self, row: int) -> None:
        draft = self._selected_draft()
        if not draft or row < 0 or row >= len(draft.revisions):
            self.diff_view.clear()
            self.stats_label.clear()
            self.compliance_list.clear()
            self.compliance_title.setText("Select a draft to see its checks.")
            return
        rev = draft.revisions[row]
        if row > 0:
            prior = draft.revisions[row - 1]
            diff = self._queue.compute_diff(
                draft.draft_id, prior.version, rev.version
            )
            self.diff_view.setPlainText(diff or "(No text changes in this revision)")
            stats = analyze_text(rev.body, prior_text=prior.body)
            self.stats_label.setText(stats.summary(prior_version=prior.version))
        else:
            self.diff_view.setPlainText("(Initial revision — no prior diff)")
            stats = analyze_text(rev.body)
            self.stats_label.setText(stats.summary())
        self.compliance_title.setText(f"Checks for saved revision v{rev.version}")
        self._show_compliance(rev.checks)

    def _show_live_checks(self) -> None:
        draft = self._selected_draft()
        if not draft:
            return
        subject = self.subject_input.text().strip() or None
        brief = find_brief(self._queue, draft.brief_id)
        if brief is None:
            self.compliance_title.setText(
                "Brief not stored: save the revision to run basic checks."
            )
            self.compliance_list.clear()
            return
        self.compliance_title.setText("Live checks for unsaved text")
        body = self.body_input.toPlainText()
        self._show_compliance(
            run_guideline_checks(brief, draft.channel, body, subject)
        )

    def _show_compliance(self, checks: List[GuidelineCheck]) -> None:
        colors = status_pill_colors(self._theme_mode)  # type: ignore[arg-type]
        self.compliance_list.clear()
        for check in checks:
            detail = check.detail
            if "skipped" in detail:
                status, key = "NOT CHECKED", "neutral"
            elif check.passed:
                status, key = "PASS", "pass"
            else:
                status, key = "FAIL", "fail"
                # Basic core checks word a failed length check as "within limit".
                detail = detail.replace("within limit", "exceeds limit")
            item = QListWidgetItem(
                f"{status} · {check.rule.replace('_', ' ')}: {detail}"
            )
            item.setForeground(QColor(colors[f"{key}_fg"]))
            item.setBackground(QColor(colors[f"{key}_bg"]))
            self.compliance_list.addItem(item)

    def _populate_compare(self, draft: Optional[DraftItem]) -> None:
        while self.compare_layout.count():
            widget = self.compare_layout.takeAt(0).widget()
            if widget:
                widget.hide()
                widget.deleteLater()
        if not draft:
            return
        siblings = [
            d
            for d in self._queue.list_drafts()
            if d.brief_id == draft.brief_id and d.latest_revision
        ]
        for sibling in siblings:
            rev = sibling.latest_revision
            box = QGroupBox(f"{sibling.channel} · {status_label(sibling.status)}")
            box.setMinimumWidth(220)
            column = QVBoxLayout(box)
            text = QPlainTextEdit()
            text.setReadOnly(True)
            subject = f"Subject: {rev.subject}\n\n" if rev.subject else ""
            text.setPlainText(subject + rev.body)
            column.addWidget(text)
            open_button = QPushButton("Edit")
            open_button.setObjectName("secondaryButton")
            open_button.clicked.connect(
                lambda _checked=False, did=sibling.draft_id: self._open_sibling(did)
            )
            column.addWidget(open_button)
            self.compare_layout.addWidget(box)

    def _open_sibling(self, draft_id: str) -> None:
        def open_draft() -> None:
            self.status_filter.setCurrentIndex(0)
            self.channel_filter.setCurrentIndex(0)
            self.select_draft(draft_id)
            self.tabs.setCurrentIndex(0)

        # Deferred: loading a draft rebuilds the column holding this button.
        QTimer.singleShot(0, open_draft)

    # -- actions -----------------------------------------------------------

    def _name(self, fallback: str) -> str:
        return self.author_input.text().strip() or fallback

    def _after_change(self, draft_id: str) -> None:
        self._loaded = self._editor_text()
        self.note_input.clear()
        self.refresh_queue_list()
        self.draft_updated.emit(draft_id)

    def _save_revision(self) -> None:
        draft = self._selected_draft()
        if not draft or not self.is_dirty():
            return
        body = self.body_input.toPlainText()
        if not body.strip():
            QMessageBox.warning(self, "Save revision", "The body cannot be empty.")
            return
        subject = self.subject_input.text().strip() or None
        try:
            self._queue.revise(
                draft.draft_id,
                body,
                self._name("editor"),
                self.note_input.text().strip(),
                subject=subject,
                brief=find_brief(self._queue, draft.brief_id),
            )
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Save revision failed", str(exc))
            return
        self._after_change(draft.draft_id)

    def _approve(self) -> None:
        draft = self._selected_draft()
        if not draft or not draft.latest_revision:
            return
        if self.is_dirty():
            QMessageBox.warning(self, "Approve", "Save the revision before approving it.")
            return
        failed = [c.rule for c in draft.latest_revision.checks if not c.passed]
        if failed:
            answer = QMessageBox.question(
                self,
                "Failed checks",
                f"This revision fails: {', '.join(failed)}.\nApprove anyway?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return
        try:
            self._queue.approve(draft.draft_id, self._name("reviewer"))
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Approve failed", str(exc))
            return
        self._after_change(draft.draft_id)

    def _request_changes(self) -> None:
        draft = self._selected_draft()
        if not draft or self.is_dirty():
            return
        note = self.note_input.text().strip()
        if not note:
            QMessageBox.warning(
                self, "Request changes", "Describe the requested change in Note."
            )
            self.note_input.setFocus()
            return
        try:
            self._queue.request_changes(draft.draft_id, self._name("reviewer"), note)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Request changes failed", str(exc))
            return
        self._after_change(draft.draft_id)
