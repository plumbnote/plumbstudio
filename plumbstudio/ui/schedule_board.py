"""Schedule board: plan when approved copy goes out and tick it off. Nothing is published."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QDate, QDateTime, Qt, QTimeZone, Signal
from PySide6.QtGui import QColor, QTextCharFormat
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCalendarWidget,
    QComboBox,
    QDateTimeEdit,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from plumbstudio.models import ScheduleRecord, status_label
from plumbstudio.queue import EditorialQueue
from plumbstudio.scheduler import LocalSchedulingAdapter, parse_utc as _parse_utc
from plumbstudio.ui.checklist_widget import PrePublishChecklistWidget
from plumbstudio.ui.theme import status_pill_colors

COLUMNS = ("When (UTC)", "Channel", "Draft", "Revision", "Status", "Schedule ID")
STATUS_COLUMN = 4


class ScheduleBoardWidget(QWidget):
    """Schedule approved drafts, calendar view, manual tick-off and exports."""

    schedules_changed = Signal()
    status_message = Signal(str)

    def __init__(
        self,
        queue: EditorialQueue,
        scheduler: LocalSchedulingAdapter,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._queue = queue
        self._scheduler = scheduler
        self._theme_mode = "dark"
        self._day_filter: Optional[QDate] = None

        self.draft_selector = QComboBox()
        self.draft_selector.setObjectName("scheduleDraftSelector")
        self.draft_selector.setPlaceholderText("No approved drafts yet")
        self.schedule_datetime = QDateTimeEdit()
        self.schedule_datetime.setTimeZone(QTimeZone(b"UTC"))
        self.schedule_datetime.setDisplayFormat("yyyy-MM-dd HH:mm 'UTC'")
        self.schedule_datetime.setCalendarPopup(True)
        self.schedule_datetime.setDateTime(
            QDateTime.currentDateTimeUtc().addSecs(3600)
        )
        self.schedule_datetime.setObjectName("scheduleDateTime")

        self.schedule_btn = QPushButton("Schedule")
        self.schedule_btn.setObjectName("scheduleBtn")
        self.publish_note = QLabel(
            "PlumbStudio plans posting dates; it does not publish to any channel. "
            "Export the calendar or the copy, post it yourself, then mark it posted here."
        )
        self.publish_note.setObjectName("mutedLabel")
        self.publish_note.setWordWrap(True)
        self.run_due_btn = QPushButton("Mark Due as Posted")
        self.run_due_btn.setObjectName("scheduleRunDueBtn")
        self.run_due_btn.setProperty("secondary", True)
        self.run_due_btn.setToolTip(
            "Records every item whose time has passed as posted. Nothing is sent."
        )
        self.mark_delivered_btn = QPushButton("Mark Posted")
        self.mark_delivered_btn.setObjectName("secondaryButton")
        self.mark_delivered_btn.setToolTip("Records the selected item as posted. Nothing is sent.")
        self.reschedule_btn = QPushButton("Reschedule Selected")
        self.reschedule_btn.setObjectName("scheduleRescheduleBtn")
        self.reschedule_btn.setProperty("secondary", True)
        self.reschedule_btn.setToolTip("Move the selected item to the date and time chosen above.")
        self.reschedule_btn.setAccessibleName("Reschedule selected item")
        self.export_json_btn = QPushButton("Export JSON…")
        self.export_json_btn.setObjectName("secondaryButton")
        self.export_csv_btn = QPushButton("Export CSV…")
        self.export_csv_btn.setObjectName("secondaryButton")
        self.export_ics_btn = QPushButton("Export .ics…")
        self.export_ics_btn.setObjectName("scheduleExportIcsBtn")
        self.export_ics_btn.setProperty("secondary", True)
        self.export_ics_btn.setAccessibleName("Export campaign calendar as iCalendar (.ics)")

        self.calendar = QCalendarWidget()
        self.calendar.setObjectName("scheduleCalendar")
        self.calendar.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
        self.show_all_btn = QPushButton("Show all dates")
        self.show_all_btn.setObjectName("secondaryButton")
        self.filter_label = QLabel()
        self.filter_label.setObjectName("mutedLabel")

        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(list(COLUMNS))
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setStretchLastSection(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setObjectName("scheduleTable")

        form = QFormLayout()
        form.addRow("Approved draft", self.draft_selector)
        form.addRow("Post at (UTC)", self.schedule_datetime)
        schedule_row = QHBoxLayout()
        schedule_row.addLayout(form, 1)
        schedule_row.addWidget(self.schedule_btn, 0, Qt.AlignBottom)
        schedule_group = QGroupBox("Schedule an approved draft")
        schedule_group.setLayout(schedule_row)

        calendar_panel = QWidget()
        calendar_layout = QVBoxLayout(calendar_panel)
        calendar_layout.setContentsMargins(0, 0, 0, 0)
        calendar_layout.addWidget(self.calendar, 1)
        calendar_layout.addWidget(self.show_all_btn)

        table_panel = QWidget()
        table_layout = QVBoxLayout(table_panel)
        table_layout.setContentsMargins(0, 0, 0, 0)
        table_layout.addWidget(self.filter_label)
        table_layout.addWidget(self.table, 1)

        split = QSplitter(Qt.Horizontal)
        split.addWidget(calendar_panel)
        split.addWidget(table_panel)
        split.setChildrenCollapsible(False)
        split.setSizes([360, 600])
        split.setStretchFactor(1, 1)

        action_row = QHBoxLayout()
        action_row.addWidget(self.run_due_btn)
        action_row.addWidget(self.mark_delivered_btn)
        action_row.addWidget(self.reschedule_btn)
        action_row.addStretch()
        action_row.addWidget(self.export_ics_btn)
        action_row.addWidget(self.export_json_btn)
        action_row.addWidget(self.export_csv_btn)

        self.checklist_widget = PrePublishChecklistWidget(queue.workspace_path.parent)

        layout = QVBoxLayout(self)
        layout.addWidget(self.publish_note)
        layout.addWidget(schedule_group)
        layout.addWidget(self.checklist_widget)
        layout.addWidget(split, 1)
        layout.addLayout(action_row)

        self.schedule_btn.clicked.connect(self._schedule_selected)
        self.run_due_btn.clicked.connect(self._run_due)
        self.mark_delivered_btn.clicked.connect(self._mark_delivered)
        self.reschedule_btn.clicked.connect(lambda _checked=False: self.reschedule_selected())
        self.export_ics_btn.clicked.connect(self._export_ics_dialog)
        self.export_json_btn.clicked.connect(self._export_json_dialog)
        self.export_csv_btn.clicked.connect(self._export_csv_dialog)
        self.calendar.clicked.connect(self.filter_by_day)
        self.show_all_btn.clicked.connect(
            lambda _checked=False: self.filter_by_day(None)
        )
        self.table.itemSelectionChanged.connect(self._update_actions)

        self.refresh()

    def set_context(
        self, queue: EditorialQueue, scheduler: LocalSchedulingAdapter
    ) -> None:
        """Swap queue and scheduler together, so they never mix workspaces."""
        self._queue = queue
        self._scheduler = scheduler
        self._day_filter = None
        self.checklist_widget.set_workspace_dir(queue.workspace_path.parent)
        self.table.clearSelection()
        self.refresh()

    def set_theme_mode(self, mode: str) -> None:
        self._theme_mode = mode
        self.refresh()

    def filter_by_day(self, day: Optional[QDate]) -> None:
        self._day_filter = day
        self.refresh()

    def refresh(self) -> None:
        self._populate_draft_selector()
        self._populate_table()
        self._highlight_calendar()
        self._update_actions()

    def _populate_draft_selector(self) -> None:
        current = self.draft_selector.currentData()
        self.draft_selector.blockSignals(True)
        self.draft_selector.clear()
        for draft in self._queue.list_drafts(status="approved"):
            rev = draft.latest_revision
            preview = " ".join((rev.subject or rev.body).split())[:50] if rev else ""
            self.draft_selector.addItem(
                f"{draft.channel} · {preview} ({draft.draft_id})", draft.draft_id
            )
        if self.draft_selector.count():
            self.draft_selector.setCurrentIndex(
                max(self.draft_selector.findData(current), 0)
            )
        self.draft_selector.blockSignals(False)

    def _record_date(self, record: ScheduleRecord) -> Optional[QDate]:
        parsed = _parse_utc(record.scheduled_for)
        if parsed is None:
            return None
        return QDate(parsed.year, parsed.month, parsed.day)

    def _highlight_calendar(self) -> None:
        # A null date clears every previously formatted day.
        self.calendar.setDateTextFormat(QDate(), QTextCharFormat())
        colors = status_pill_colors(self._theme_mode)  # type: ignore[arg-type]
        counts: dict = {}
        for record in self._scheduler.list_schedules():
            day = self._record_date(record)
            if day is not None:
                key = (day.year(), day.month(), day.day())
                counts[key] = counts.get(key, 0) + 1
        for key, count in counts.items():
            highlight = QTextCharFormat()
            highlight.setBackground(QColor(colors["pass_bg"]))
            highlight.setForeground(QColor(colors["pass_fg"]))
            highlight.setToolTip(f"{count} scheduled item(s)")
            self.calendar.setDateTextFormat(QDate(*key), highlight)

    def _populate_table(self) -> None:
        selected = self._selected_schedule_id()
        records = sorted(
            self._scheduler.list_schedules(), key=lambda r: r.scheduled_for
        )
        if self._day_filter is not None:
            records = [r for r in records if self._record_date(r) == self._day_filter]
            day = self._day_filter.toString("yyyy-MM-dd")
            self.filter_label.setText(f"Scheduled for {day}: {len(records)}")
        else:
            self.filter_label.setText(
                f"All scheduled items: {len(records)}"
                if records
                else "Nothing scheduled yet. Approve a draft, then schedule it above."
            )
        colors = status_pill_colors(self._theme_mode)  # type: ignore[arg-type]
        keys = {"delivered": "pass", "failed": "fail", "scheduled": "accent"}

        self.table.blockSignals(True)
        self.table.clearSelection()
        self.table.setRowCount(len(records))
        for row, record in enumerate(records):
            parsed = _parse_utc(record.scheduled_for)
            values = [
                parsed.strftime("%Y-%m-%d %H:%M") if parsed else record.scheduled_for,
                record.channel,
                record.draft_id,
                f"v{record.revision}",
                status_label(record.status),
                record.schedule_id,
            ]
            for col, value in enumerate(values):
                self.table.setItem(row, col, QTableWidgetItem(str(value)))
            self.table.item(row, 0).setData(Qt.UserRole, record.schedule_id)
            key = keys.get(record.status, "neutral")
            status_item = self.table.item(row, STATUS_COLUMN)
            status_item.setForeground(QColor(colors[f"{key}_fg"]))
            status_item.setBackground(QColor(colors[f"{key}_bg"]))
            if record.error:
                status_item.setToolTip(record.error)
            if record.schedule_id == selected:
                self.table.selectRow(row)
        self.table.blockSignals(False)

    def _update_actions(self) -> None:
        record = self._scheduler.schedules.get(self._selected_schedule_id() or "")
        self.mark_delivered_btn.setEnabled(
            record is not None and record.status == "scheduled"
        )
        self.reschedule_btn.setEnabled(record is not None and record.status != "delivered")
        self.schedule_btn.setEnabled(self.draft_selector.count() > 0)

    def _selected_schedule_id(self) -> Optional[str]:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return None
        item = self.table.item(rows[0].row(), 0)
        return item.data(Qt.UserRole) if item else None

    def scheduled_for_iso(self) -> str:
        seconds = self.schedule_datetime.dateTime().toSecsSinceEpoch()
        moment = datetime.fromtimestamp(seconds, tz=timezone.utc)
        return moment.isoformat().replace("+00:00", "Z")

    def schedule_draft_id(self, draft_id: str, when: Optional[str] = None) -> str:
        when = when or self.scheduled_for_iso()
        draft = self._queue.get_draft(draft_id)
        if not draft:
            raise ValueError(f"Draft {draft_id} not found")
        record = self._scheduler.schedule(draft, when)
        self._queue.save()
        self.refresh()
        self.schedules_changed.emit()
        return record.schedule_id

    def _schedule_selected(self) -> None:
        draft_id = self.draft_selector.currentData()
        if not draft_id:
            self.status_message.emit("No approved draft selected.")
            return
        try:
            self.schedule_draft_id(draft_id, self.scheduled_for_iso())
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Schedule failed", str(exc))
            return
        self.status_message.emit(f"Scheduled draft {draft_id}.")

    def _is_stale(self, record: ScheduleRecord) -> bool:
        """True when the scheduled revision no longer holds an approval."""
        draft = self._queue.get_draft(record.draft_id)
        return (
            draft is None
            or draft.status in ("awaiting_review", "changes_requested")
            or draft.approved_revision != record.revision
        )

    def _cancel_stale(self) -> int:
        stale = [
            r
            for r in self._scheduler.list_schedules(status="scheduled")
            if self._is_stale(r)
        ]
        for record in stale:
            self._scheduler.mark_failed(
                record.schedule_id,
                "Not posted: the scheduled revision is no longer approved.",
            )
        return len(stale)

    def _mark_drafts_delivered(self, records) -> None:
        changed = False
        for record in records:
            draft = self._queue.get_draft(record.draft_id)
            if draft:
                draft.status = "delivered"
                changed = True
        if changed:
            self._queue.save()

    def _run_due(self) -> None:
        try:
            blocked = self._cancel_stale()
            delivered = self._scheduler.deliver_due()
            self._mark_drafts_delivered(delivered)
        except (OSError, ValueError, TypeError) as exc:
            # TypeError: the core cannot compare timestamps saved without a zone.
            self.refresh()
            self.schedules_changed.emit()
            QMessageBox.warning(self, "Mark due as posted failed", str(exc))
            return
        self.refresh()
        self.schedules_changed.emit()
        message = f"Marked {len(delivered)} due item(s) as posted (nothing was sent)."
        if blocked:
            message += f" Blocked {blocked} whose revision is no longer approved."
        self.status_message.emit(message)

    def _mark_delivered(self) -> None:
        record = self._scheduler.schedules.get(self._selected_schedule_id() or "")
        if record is None or record.status != "scheduled":
            self.status_message.emit("Select a scheduled item to mark as posted.")
            return
        if self._is_stale(record):
            QMessageBox.warning(
                self,
                "Mark posted",
                "The scheduled revision is no longer approved.",
            )
            return
        try:
            record = self._scheduler.mark_delivered(record.schedule_id)
            self._mark_drafts_delivered([record])
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Mark posted failed", str(exc))
            return
        self.refresh()
        self.schedules_changed.emit()
        self.status_message.emit(f"Marked {record.schedule_id} as posted (nothing was sent).")

    def reschedule_selected(self, when: Optional[str] = None) -> Optional[str]:
        """Reschedule the currently selected schedule row to ``when`` (or picker UTC time)."""
        schedule_id = self._selected_schedule_id()
        if not schedule_id:
            self.status_message.emit("Select a schedule row to reschedule.")
            return None
        new_when = when or self.scheduled_for_iso()
        try:
            record = self._scheduler.reschedule(schedule_id, new_when)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Reschedule failed", str(exc))
            return None
        self.refresh()
        self.schedules_changed.emit()
        self.status_message.emit(
            f"Rescheduled {record.schedule_id} to {record.scheduled_for}."
        )
        return record.schedule_id

    def export_ics(self, path: str | Path) -> None:
        self._scheduler.export_ics(path)

    def export_json(self, path: str | Path) -> None:
        self._scheduler.export_json(path)

    def export_csv(self, path: str | Path) -> None:
        self._scheduler.export_csv(path)

    def _export_dialog(self, suffix: str, writer) -> None:
        label = suffix.upper()
        # The default name differs from schedules.json, the live data file.
        path, _ = QFileDialog.getSaveFileName(
            self,
            f"Export schedule as {label}",
            f"schedule-export.{suffix}",
            f"{label} (*.{suffix})",
        )
        if not path:
            return
        try:
            writer(path)
        except OSError as exc:
            QMessageBox.warning(self, "Export failed", str(exc))
            return
        self.status_message.emit(f"Exported schedule to {path}")

    def _export_ics_dialog(self) -> None:
        self._export_dialog("ics", self.export_ics)

    def _export_json_dialog(self) -> None:
        self._export_dialog("json", self.export_json)

    def _export_csv_dialog(self) -> None:
        self._export_dialog("csv", self.export_csv)
