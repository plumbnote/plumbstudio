"""Draft review and revision workspace."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QSyntaxHighlighter, QTextCharFormat, QUndoStack
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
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

from plumbstudio.exporter import write_campaign_markdown
from plumbstudio.generator import run_guideline_checks
from plumbstudio.hygiene import apply_hygiene_fixes, validate_copy_hygiene
from plumbstudio.brands import drafts_for
from plumbstudio.models import BrandProfile, DraftItem, GuidelineCheck, ScheduleRecord
from plumbstudio._io import StaleFileError
from plumbstudio.queue import EditorialQueue
from plumbstudio.readability import analyze_text
from plumbstudio.scheduler import LocalSchedulingAdapter, normalize_utc
from plumbstudio.ui.ab_comparator import ABVariantComparatorWidget
from plumbstudio.models import preview_text, status_label

# The review log lists what happened, so actions read as past events ("Ada · approved v3").
_REVIEW_ACTIONS = {"approve": "approved", "request_changes": "requested changes on"}
from plumbstudio.ui.briefs import find_brief
from plumbstudio.ui.scorecard_widget import CampaignScorecardWidget
from plumbnote_common.qt.widgets import EmptyState
from plumbstudio.ui.theme import get_tokens, status_pill_colors
from plumbstudio.ui.undo_stack import push_snapshot

STATUSES = (
    "awaiting_review",
    "changes_requested",
    "approved",
    "scheduled",
    "delivered",
)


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
        scheduler: Optional[LocalSchedulingAdapter] = None,
    ) -> None:
        super().__init__(parent)
        self._queue = queue
        self._scheduler = scheduler
        self._theme_mode = theme_mode
        self._brand: Optional[BrandProfile] = None
        self._legacy_owner = ""  # the brand that drafts made before brands belong to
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
        self.draft_list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.draft_list.setAccessibleName("Editorial review queue (multi-select enabled)")
        self.draft_list.setTextElideMode(Qt.ElideRight)
        self.draft_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.empty_state = EmptyState("inbox", "No drafts yet")
        self.empty_state.setObjectName("draftEmptyState")
        self.empty_state.set_icon_color(get_tokens(theme_mode).text_muted)

        self.subject_input = QLineEdit()
        self.subject_input.setObjectName("draftSubject")
        self.subject_input.setAccessibleName("Subject")
        self.body_input = QTextEdit()
        self.body_input.setObjectName("draftBody")
        self.body_input.setAccessibleName("Body")
        self.body_input.setAcceptRichText(False)
        self.body_input.setTabChangesFocus(True)
        self.length_label = QLabel()
        self.length_label.setProperty("role", "muted")
        self.author_input = QLineEdit()
        self.author_input.setObjectName("draftAuthor")
        self.author_input.setPlaceholderText("Your name (recorded on actions)")
        self.note_input = QLineEdit()
        self.note_input.setObjectName("draftNote")
        self.note_input.setPlaceholderText("Revision note or requested change")
        self.review_log = QLabel()
        self.review_log.setProperty("role", "muted")
        self.review_log.setWordWrap(True)
        self.review_log.setTextFormat(Qt.PlainText)

        self.save_revision_btn = QPushButton("Save revision")
        self.save_revision_btn.setShortcut("Ctrl+S")
        self.save_revision_btn.setObjectName("draftSaveRevisionBtn")
        self.save_revision_btn.setToolTip("Save the edited copy as a new revision (Ctrl+S). Enabled once the copy changes.")
        self.approve_btn = QPushButton("Approve")
        self.approve_btn.setProperty("variant", "primary")
        self.approve_btn.setObjectName("draftApproveBtn")
        self.request_changes_btn = QPushButton("Request changes")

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
        self.empty_load_sample_btn = QPushButton("Load sample workspace")
        self.empty_load_sample_btn.setObjectName("emptyLoadSampleBtn")
        self.empty_load_sample_btn.setAccessibleName("Load sample workspace drafts")
        self.empty_new_brief_btn = QPushButton("Go to Brief && Brand")
        self.empty_new_brief_btn.setProperty("variant", "primary")
        self.empty_new_brief_btn.setObjectName("emptyNewBriefBtn")
        self.empty_new_brief_btn.setAccessibleName("Go to Brief and Brand editor")
        self.empty_load_sample_btn.clicked.connect(
            lambda _checked=False: self.load_sample_requested.emit()
        )
        self.empty_new_brief_btn.clicked.connect(
            lambda _checked=False: self.go_to_brief_requested.emit()
        )
        empty_actions.addWidget(self.empty_new_brief_btn)
        empty_actions.addWidget(self.empty_load_sample_btn)

        self.bulk_approve_btn = QPushButton("Bulk approve")
        self.bulk_approve_btn.setObjectName("draftBulkApproveBtn")
        self.bulk_approve_btn.setToolTip(
            "Approve every selected draft whose checks pass. Drafts with failed checks are skipped."
        )
        self.bulk_approve_btn.setAccessibleName("Bulk approve selected drafts")
        self.bulk_reschedule_btn = QPushButton("Bulk schedule")
        self.bulk_reschedule_btn.setObjectName("draftBulkRescheduleBtn")
        self.bulk_reschedule_btn.setAccessibleName("Bulk schedule or reschedule selected drafts")
        self.bulk_export_btn = QPushButton("Bulk export…")
        self.bulk_export_btn.setObjectName("draftBulkExportBtn")
        self.bulk_export_btn.setAccessibleName("Export selected drafts as Markdown")
        self.bulk_approve_btn.clicked.connect(lambda _c=False: self._bulk_approve_clicked())
        self.bulk_reschedule_btn.clicked.connect(lambda _c=False: self._bulk_reschedule_clicked())
        self.bulk_export_btn.clicked.connect(self._bulk_export_dialog)

        bulk_row = QHBoxLayout()
        bulk_row.setContentsMargins(0, 4, 0, 0)
        bulk_row.addWidget(self.bulk_approve_btn)
        bulk_row.addWidget(self.bulk_reschedule_btn)
        bulk_row.addWidget(self.bulk_export_btn)

        queue_layout.addWidget(self.draft_list, 1)
        queue_layout.addLayout(bulk_row)
        queue_layout.addWidget(self.empty_state, 1)
        queue_layout.addWidget(self.empty_state_panel)

        # Editor column
        editor_page = QWidget()
        editor_layout = QVBoxLayout(editor_page)
        editor_layout.addWidget(QLabel("Subject"))
        editor_layout.addWidget(self.subject_input)
        editor_layout.addWidget(QLabel("Body"))
        editor_layout.addWidget(self.body_input, 1)
        editor_layout.addWidget(self.length_label)

        self.hygiene_status_label = QLabel("Hygiene: OK")
        self.hygiene_status_label.setObjectName("draftHygieneStatus")
        self.hygiene_status_label.setAccessibleName("Link, UTM, and length hygiene status")
        self.hygiene_status_label.setWordWrap(True)
        self.hygiene_fix_btn = QPushButton("Fix links, UTM and length")
        self.hygiene_fix_btn.setObjectName("draftHygieneFixBtn")
        self.hygiene_fix_btn.setAccessibleName("Apply one-click link, UTM, and length hygiene fixes")
        self.hygiene_fix_btn.clicked.connect(
            lambda _c=False: self.apply_one_click_hygiene_fix()
        )
        hygiene_row = QHBoxLayout()
        hygiene_row.addWidget(self.hygiene_status_label, 1)
        hygiene_row.addWidget(self.hygiene_fix_btn)
        editor_layout.addLayout(hygiene_row)
        # Save revision belongs to the copy above it, apart from the reviewer's fields below,
        # so it is not hit by accident; it is enabled only once the copy has changed.
        save_row = QHBoxLayout()
        save_row.addStretch()
        save_row.addWidget(self.save_revision_btn)
        editor_layout.addLayout(save_row)
        editor_layout.addSpacing(16)
        review_box = QGroupBox("Review")
        review_box.setObjectName("draftReviewBox")
        identity = QFormLayout()
        identity.addRow("Your name", self.author_input)
        identity.addRow("Note", self.note_input)
        review_layout = QVBoxLayout(review_box)
        review_layout.addLayout(identity)
        review_layout.addWidget(self.review_log)
        action_row = QHBoxLayout()
        action_row.addStretch()
        action_row.addWidget(self.request_changes_btn)
        action_row.addWidget(self.approve_btn)
        review_layout.addLayout(action_row)
        editor_layout.addWidget(review_box)

        compare_page = QScrollArea()
        compare_page.setWidgetResizable(True)
        compare_body = QWidget()
        self.compare_layout = QHBoxLayout(compare_body)
        compare_page.setWidget(compare_body)

        self.ab_comparator = ABVariantComparatorWidget()
        self.ab_comparator.promote_requested.connect(self._promote_ab_variant)

        self.tabs = QTabWidget()
        self.tabs.addTab(editor_page, "Editor")
        self.tabs.addTab(compare_page, "Channels side by side")
        self.tabs.addTab(self.ab_comparator, "A/B Variants")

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

        self.scorecard_widget = CampaignScorecardWidget(theme_mode=self._theme_mode)

        layout = QVBoxLayout(self)
        layout.addWidget(self.scorecard_widget)
        layout.addWidget(split, 1)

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

    COMPACT_BELOW = 1000  # px of page width

    def set_compact(self, compact: bool) -> None:
        """Queue, editor and review one above the other when the page is narrow (900 px window)."""
        self.main_splitter.setOrientation(Qt.Vertical if compact else Qt.Horizontal)

    def set_queue(self, queue: EditorialQueue) -> None:
        self._queue = queue
        self._clear_editor()
        self.refresh_channel_filter()
        self.refresh_queue_list()

    def set_theme_mode(self, mode: str) -> None:
        self._theme_mode = mode
        self.empty_state.set_icon_color(get_tokens(mode).text_muted)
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

    def set_scheduler(self, scheduler: Optional[LocalSchedulingAdapter]) -> None:
        self._scheduler = scheduler
        self._refresh_scorecard()

    def _refresh_scorecard(self) -> None:
        drafts = self._brand_drafts()
        ids = {d.draft_id for d in drafts}
        schedules = self._scheduler.list_schedules() if self._scheduler is not None else []
        self.scorecard_widget.update_scorecard(
            drafts, schedules=[s for s in schedules if s.draft_id in ids]
        )

    def selected_draft_ids(self) -> List[str]:
        """Return all draft IDs currently selected in the multi-select queue list."""
        ids: List[str] = []
        for item in self.draft_list.selectedItems():
            did = item.data(Qt.UserRole)
            if did and did not in ids:
                ids.append(did)
        if not ids and self._current_draft_id:
            ids.append(self._current_draft_id)
        return ids

    def _snapshot_queue_and_schedules(self) -> dict:
        return {
            "drafts": {did: d.to_dict() for did, d in self._queue.drafts.items()},
            "schedules": (
                {sid: s.to_dict() for sid, s in self._scheduler.schedules.items()}
                if self._scheduler is not None
                else None
            ),
        }

    def _restore_queue_and_schedules(self, state: dict) -> None:
        self._queue.check_unchanged(self._scheduler)  # refuse before either file is written
        self._queue.drafts = {
            did: DraftItem.from_dict(dict(ddata))
            for did, ddata in state["drafts"].items()
        }
        self._queue.save()
        if self._scheduler is not None and state.get("schedules") is not None:
            self._scheduler.schedules = {
                sid: ScheduleRecord.from_dict(dict(sdata))
                for sid, sdata in state["schedules"].items()
            }
            self._scheduler.save()
        self.refresh_queue_list()
        if self._current_draft_id:
            self.select_draft(self._current_draft_id)
        self.draft_updated.emit(self._current_draft_id or "")

    def bulk_approve(
        self,
        draft_ids: Optional[List[str]] = None,
        reviewer: Optional[str] = None,
    ) -> int:
        """Approve all selected drafts with Undo/Redo support."""
        self.bulk_skipped_failed = 0
        targets = draft_ids if draft_ids is not None else self.selected_draft_ids()
        if not targets:
            return 0
        who = (reviewer or self.author_input.text().strip() or "reviewer")
        if who.lower() == "generator":
            who = "reviewer"

        before = self._snapshot_queue_and_schedules()
        approved_count = 0
        for did in targets:
            draft = self._queue.get_draft(did)
            if draft and draft.revisions and draft.status not in ("scheduled", "delivered"):
                # A failed check needs a person to look at that draft, not a batch click.
                if any(not c.passed for c in draft.latest_revision.checks):
                    self.bulk_skipped_failed += 1
                    continue
                self._queue.approve(did, who, note="Bulk approved")
                approved_count += 1

        if approved_count:
            push_snapshot(
                self._undo_stack,
                f"Bulk approve {approved_count} draft(s)",
                before,
                self._snapshot_queue_and_schedules(),
                self._restore_queue_and_schedules,
                self._snapshot_queue_and_schedules,
            )
            self.refresh_queue_list()
            self.draft_updated.emit(targets[0])
        return approved_count

    def _bulk_approve_clicked(self) -> None:
        self.bulk_approve()
        if self.bulk_skipped_failed:
            QMessageBox.information(
                self,
                "Bulk approve",
                f"{self.bulk_skipped_failed} draft(s) were not approved because a guideline check "
                "fails. Open each one, fix it or approve it individually.",
            )

    def bulk_reschedule(
        self,
        draft_ids: Optional[List[str]] = None,
        when: Optional[str] = None,
        scheduler: Optional[LocalSchedulingAdapter] = None,
    ) -> int:
        """Schedule approved or reschedule pending drafts for all selected IDs with Undo/Redo."""
        self.bulk_skipped = 0
        sched = scheduler or self._scheduler
        if sched is None:
            return 0
        targets = draft_ids if draft_ids is not None else self.selected_draft_ids()
        if not targets:
            return 0
        target_when = when or (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()  # normalised by the scheduler

        prev_scheduler = self._scheduler
        self._scheduler = sched
        before = self._snapshot_queue_and_schedules()
        updated = 0
        stale: Optional[StaleFileError] = None
        for did in targets:
            draft = self._queue.get_draft(did)
            if not draft:
                continue
            # Only a live schedule of the approved revision moves; the core refuses stale ones.
            existing = [
                s
                for s in sched.list_schedules(status="scheduled")
                if s.draft_id == did and s.revision == draft.approved_revision
            ]
            try:
                self._queue.check_unchanged(sched)
                if existing:
                    sched.reschedule(existing[-1].schedule_id, target_when, drafts=self._queue.drafts)
                    self._queue.save()
                elif draft.status == "approved":
                    sched.schedule(draft, target_when)
                    self._queue.save()
                else:
                    self.bulk_skipped += 1
                    continue
            except StaleFileError as exc:
                stale = exc  # not "skipped": another program changed the files, so stop and say so
                break
            except ValueError:
                self.bulk_skipped += 1
                continue
            updated += 1

        if updated:
            push_snapshot(
                self._undo_stack,
                f"Bulk schedule {updated} draft(s)",
                before,
                self._snapshot_queue_and_schedules(),
                self._restore_queue_and_schedules,
                self._snapshot_queue_and_schedules,
            )
            self.refresh_queue_list()
            self.draft_updated.emit(targets[0])
        else:
            self._scheduler = prev_scheduler
        if stale and updated:
            raise StaleFileError(f"Scheduled {updated} draft(s) (undo with Ctrl+Z), then stopped: {stale}")
        if stale:
            raise stale
        return updated

    def _bulk_reschedule_clicked(self) -> None:
        in_two_hours = datetime.now(timezone.utc) + timedelta(hours=2)
        default = normalize_utc(in_two_hours.replace(minute=0, second=0).isoformat())
        when, ok = QInputDialog.getText(
            self,
            "Bulk schedule",
            "Post the selected approved drafts at (UTC, ISO-8601):",
            text=default,
        )
        if not ok or not when.strip():
            return
        try:
            updated = self.bulk_reschedule(when=normalize_utc(when))
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Bulk schedule failed", str(exc))
            return
        if self.bulk_skipped:
            QMessageBox.information(
                self,
                "Bulk schedule",
                f"Scheduled {updated}. Skipped {self.bulk_skipped} draft(s) that are not approved "
                "at their current revision.",
            )

    def bulk_export_markdown(
        self, path: str | Path, draft_ids: Optional[List[str]] = None
    ) -> Path:
        """Export selected drafts (or all drafts if none selected) to Markdown."""
        targets = draft_ids if draft_ids is not None else self.selected_draft_ids()
        if targets:
            drafts = [d for d in self._queue.list_drafts() if d.draft_id in set(targets)]
        else:
            drafts = self._queue.list_drafts()
        schedules = (
            [s for s in self._scheduler.list_schedules() if not targets or s.draft_id in set(targets)]
            if self._scheduler is not None
            else []
        )
        return write_campaign_markdown(path, drafts, schedules=schedules)

    def _bulk_export_dialog(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Export selected drafts as Markdown", "selected_drafts.md", "Markdown (*.md)"
        )
        if path:
            try:
                self.bulk_export_markdown(path)
            except (OSError, ValueError) as exc:
                QMessageBox.warning(self, "Bulk export failed", str(exc))

    def _promote_ab_variant(self, copy_text: str) -> None:
        before = self.snapshot_editor_state()
        self.body_input.setPlainText(copy_text)
        self.record_draft_edit(before, "Promote A/B variant")
        self.tabs.setCurrentIndex(0)
        self.run_hygiene_check()

    def run_hygiene_check(self) -> int:
        """Validate current editor text for channel length, link/UTM, and whitespace hygiene."""
        draft = self._selected_draft()
        channel = draft.channel if draft else "Email"
        brief = find_brief(self._queue, draft.brief_id) if draft else None
        max_len = (
            brief.brand.channel_max_lengths.get(channel)
            if brief and brief.brand
            else None
        )
        issues = validate_copy_hygiene(
            self.body_input.toPlainText(), channel=channel, max_length=max_len
        )
        if not issues:
            self.hygiene_status_label.setText("Hygiene: All link, UTM & length checks clean.")
        else:
            self.hygiene_status_label.setText(
                f"Hygiene: {len(issues)} issue(s) — {issues[0].detail}"
            )
        return len(issues)

    def apply_one_click_hygiene_fix(self) -> List[str]:
        """Apply one-click hygiene fixes to current draft body with Undo/Redo support."""
        draft = self._selected_draft()
        channel = draft.channel if draft else "Email"
        brief = find_brief(self._queue, draft.brief_id) if draft else None
        max_len = (
            brief.brand.channel_max_lengths.get(channel)
            if brief and brief.brand
            else None
        )
        before = self.snapshot_editor_state()
        fixed, applied = apply_hygiene_fixes(
            self.body_input.toPlainText(),
            channel=channel,
            max_length=max_len,
        )
        if applied:
            self.body_input.setPlainText(fixed)
            self.record_draft_edit(before, "One-click hygiene fix")
        self.run_hygiene_check()
        return applied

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

    def set_brand(self, brand: Optional[BrandProfile], legacy_owner: str = "") -> None:
        """Show only this brand's drafts (and drafts made before brands, under a real brand)."""
        if (brand, legacy_owner) == (self._brand, self._legacy_owner):
            return
        self._brand, self._legacy_owner = brand, legacy_owner
        self.refresh_channel_filter()
        self.refresh_queue_list()

    def _brand_drafts(self, status: Optional[str] = None, channel: Optional[str] = None) -> List[DraftItem]:
        return drafts_for(self._queue.list_drafts(status=status, channel=channel), self._brand, self._legacy_owner)

    def refresh_channel_filter(self) -> None:
        current = self.channel_filter.currentData()
        self.channel_filter.blockSignals(True)
        self.channel_filter.clear()
        self.channel_filter.addItem("All channels", "")
        for channel in sorted({d.channel for d in self._brand_drafts()}):
            self.channel_filter.addItem(channel, channel)
        idx = self.channel_filter.findData(current)
        if idx >= 0:
            self.channel_filter.setCurrentIndex(idx)
        self.channel_filter.blockSignals(False)

    def refresh_queue_list(self) -> None:
        """Rebuild the list, keeping the selection and any unsaved edits."""
        status = self.status_filter.currentData() or None
        channel = self.channel_filter.currentData() or None
        drafts = self._brand_drafts(status=status, channel=channel)
        all_drafts = self._brand_drafts()
        dirty = self.is_dirty()
        prev_selected_ids = {
            item.data(Qt.UserRole)
            for item in self.draft_list.selectedItems()
            if item.data(Qt.UserRole)
        }
        selected = None
        self.draft_list.blockSignals(True)
        self.draft_list.clear()
        for draft in drafts:
            rev = draft.latest_revision
            preview = (rev.subject or rev.body) if rev else ""
            preview = preview_text(preview, 48)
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
        for row in range(self.draft_list.count()):
            row_item = self.draft_list.item(row)
            if row_item.data(Qt.UserRole) in prev_selected_ids:
                row_item.setSelected(True)
        self.draft_list.blockSignals(False)
        self.empty_state_panel.setVisible(not all_drafts)
        self._refresh_scorecard()

        if not all_drafts:
            self.empty_state.set_text("No drafts yet", "Generate drafts from a brief, or load the sample workspace.", "inbox")
        elif not drafts:
            self.empty_state.set_text("No drafts match these filters", "Change the status or channel filter.", "search")
        self.empty_state.set_icon_color(get_tokens(self._theme_mode).text_muted)
        self.empty_state.setVisible(not drafts)
        self.draft_list.setVisible(bool(drafts))

        if not dirty:
            if selected is not None:
                self._load_draft(self._selected_draft())
            else:
                self._clear_editor()

    def select_draft(self, draft_id: str) -> None:
        for attempt in range(2):
            for row in range(self.draft_list.count()):
                if self.draft_list.item(row).data(Qt.UserRole) == draft_id:
                    self.draft_list.setCurrentRow(row)
                    return
            if attempt or not self._queue.get_draft(draft_id):
                return
            # The draft exists but the list filters hide it: show everything.
            self.status_filter.setCurrentIndex(0)
            self.channel_filter.setCurrentIndex(0)
            self.refresh_queue_list()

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
                f"{note.author} · {_REVIEW_ACTIONS.get(note.action, note.action)} v{note.revision}"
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
        # No dead buttons: these need a draft to act on.
        has_drafts = self.draft_list.count() > 0
        for button in (self.bulk_approve_btn, self.bulk_reschedule_btn, self.bulk_export_btn):
            button.setEnabled(has_drafts)
        self.hygiene_fix_btn.setEnabled(draft is not None)
        if draft is None:
            self.length_label.setText("")
            return
        combined = f"{self.subject_input.text()} {self.body_input.toPlainText()}"
        text = f"{len(combined.strip())} characters"
        if dirty:
            text += " · unsaved changes"
        self.length_label.setText(text)
        self.run_hygiene_check()
        draft = self._selected_draft()
        if draft:
            self.ab_comparator.set_context(
                draft.channel,
                find_brief(self._queue, draft.brief_id),
                current_body=self.body_input.toPlainText(),
                context_key=draft.draft_id,
            )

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
        # Failures first: the panel is short and a failed check must not need scrolling.
        for check in sorted(checks, key=lambda c: c.passed):
            # Status comes from the check, never from its detail text (which quotes user copy).
            detail = check.detail
            status, key = ("PASS", "pass") if check.passed else ("FAIL", "fail")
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
            # The reviewer just answered "Approve anyway"; the queue records the override.
            self._queue.approve(draft.draft_id, self._name("reviewer"), allow_failed=bool(failed))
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
