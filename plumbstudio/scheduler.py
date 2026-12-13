"""Local scheduling of approved drafts.

PlumbStudio keeps a calendar of when approved copy should go out and lets you
tick items off. It has no publishing integration: the ``delivered`` status
means "a person marked this as posted".
"""

from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Mapping, Optional

from ._io import RefusedError, file_stamp, guard_unchanged, read_json, refuse_data_file, utc_now_iso, write_json_atomic
from .models import DraftItem, ScheduleRecord, status_label

# PlumbStudio schedules and tracks; it never posts anywhere. This is the receipt
# stored when a schedule is ticked off, so exports cannot be read as proof of sending.
MANUAL_RECEIPT = "marked posted manually in PlumbStudio (nothing was sent)"


def parse_utc(value: str) -> Optional[datetime]:
    """Parse an ISO-8601 timestamp as UTC (naive values are UTC); None if invalid."""
    try:
        parsed = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def normalize_utc(value: str) -> str:
    """Return ``value`` as ``YYYY-MM-DDTHH:MM:SSZ`` or raise an actionable ValueError."""
    parsed = parse_utc(value)
    if parsed is None:
        raise ValueError(
            f"Invalid date/time {value!r}. Use ISO-8601, for example 2026-12-01T10:00:00Z."
        )
    return parsed.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _plan_time(value: str, allow_past: bool) -> str:
    """Normalise a time for a schedule; a past time would be "due" at once, so it needs opting in."""
    normalized = normalize_utc(value)
    if not allow_past and parse_utc(normalized) < datetime.now(timezone.utc) - timedelta(minutes=1):
        raise ValueError(
            f"{normalized} is in the past, so it would be due immediately. "
            "Choose a future time, or allow it on purpose (CLI: schedule --allow-past)."
        )
    return normalized


STALE_ERROR = "Not posted: the scheduled revision is no longer approved."


def schedules_path_for(workspace_path: str | Path) -> Path:
    """The schedule file that belongs to a workspace (shared by the CLI and the app)."""
    workspace = Path(workspace_path)
    if workspace.name == "workspace.json":
        return workspace.with_name("schedules.json")
    return workspace.with_name(f"{workspace.stem}.schedules.json")


def is_stale(record: ScheduleRecord, draft: Optional[DraftItem]) -> bool:
    """True when the scheduled revision no longer holds an approval (revised, sent back or gone)."""
    return (
        draft is None
        or draft.status not in ("approved", "scheduled", "delivered")
        or draft.approved_revision != record.revision
    )


class LocalSchedulingAdapter:
    """Local JSON-backed scheduling adapter."""

    def __init__(self, workspace_path: Optional[str] = None):
        self.workspace_path = Path(workspace_path or ".plumbstudio/schedules.json")
        self.workspace_path.parent.mkdir(parents=True, exist_ok=True)
        self.schedules: Dict[str, ScheduleRecord] = {}
        self.load()

    def _validate_draft_approved(self, draft: DraftItem) -> None:
        """Validate that a draft is approved and the latest revision is the approved revision."""
        if draft.status != "approved":
            raise RefusedError(f"Draft {draft.draft_id} is not approved (status: {draft.status})")

        if draft.approved_revision is None:
            raise RefusedError(f"Draft {draft.draft_id} has no approved revision")

        latest_revision = draft.latest_revision
        if latest_revision is None:
            raise ValueError(f"Draft {draft.draft_id} has no revisions")

        if latest_revision.version != draft.approved_revision:
            raise RefusedError(
                f"Draft {draft.draft_id} latest revision ({latest_revision.version}) "
                f"does not match approved revision ({draft.approved_revision})"
            )

    def _refuse_second_open(self, draft_id: str, revision: Optional[int]) -> None:
        """One open schedule per approved revision, so the same copy is never posted twice."""
        for record in self.list_schedules(status="scheduled"):
            if record.draft_id == draft_id and record.revision == revision:
                raise RefusedError(
                    f"Draft {draft_id} v{revision} is already scheduled as "
                    f"{record.schedule_id}; reschedule that instead."
                )

    def schedule(self, draft: DraftItem, scheduled_for: str, allow_past: bool = False) -> ScheduleRecord:
        """
        Schedule an approved draft for delivery.

        Args:
            draft: The approved draft to schedule.
            scheduled_for: ISO-8601 datetime string for when to deliver.

        Returns:
            The created ScheduleRecord.

        Raises:
            ValueError: If draft is not approved or latest revision doesn't match approved.
        """
        self._validate_draft_approved(draft)
        scheduled_for = _plan_time(scheduled_for, allow_past)
        self._refuse_second_open(draft.draft_id, draft.approved_revision)
        open_records = [r for r in self.list_schedules(status="scheduled") if r.draft_id == draft.draft_id]
        for record in open_records:  # older revisions: superseded, never posted
            record.status, record.error = "failed", STALE_ERROR

        schedule = ScheduleRecord(
            draft_id=draft.draft_id,
            channel=draft.channel,
            revision=draft.approved_revision,
            scheduled_for=scheduled_for,
            adapter="local",
            status="scheduled",
        )

        self.schedules[schedule.schedule_id] = schedule
        draft.status = "scheduled"
        self.save()
        return schedule

    def cancel_stale(self, drafts: Mapping[str, DraftItem]) -> List[ScheduleRecord]:
        """Fail every open schedule whose revision is no longer approved; returns them."""
        stale = [r for r in self.list_schedules(status="scheduled") if is_stale(r, drafts.get(r.draft_id))]
        for record in stale:
            record.status, record.error = "failed", STALE_ERROR
        if stale:
            self.save()
        return stale

    def _tick_off(self, record: ScheduleRecord, draft: DraftItem, receipt: Optional[str]) -> None:
        record.status = "delivered"
        record.delivered_at = utc_now_iso()
        record.receipt = receipt or MANUAL_RECEIPT
        draft.status = "delivered"

    def mark_delivered(
        self, schedule_id: str, *, drafts: Mapping[str, DraftItem], receipt: Optional[str] = None
    ) -> ScheduleRecord:
        """Mark a scheduled item as posted and its draft as delivered (the caller saves the queue).

        Refused when the scheduled revision is no longer approved, so a revision nobody
        approved can never be recorded as posted.
        """
        schedule = self.schedules.get(schedule_id)
        if not schedule:
            raise ValueError(f"Schedule {schedule_id} not found")
        if schedule.status != "scheduled":
            raise RefusedError(f"Schedule {schedule_id} is {status_label(schedule.status).lower()}, not scheduled")
        draft = drafts.get(schedule.draft_id)
        if is_stale(schedule, draft):
            self.cancel_stale(drafts)
            raise RefusedError(
                f"Schedule {schedule_id}: draft {schedule.draft_id} v{schedule.revision} is no longer "
                "approved. Approve the current revision and schedule it again."
            )
        self._tick_off(schedule, draft, receipt)
        self.save()
        return schedule

    def mark_failed(self, schedule_id: str, error: str) -> ScheduleRecord:
        """Mark a scheduled item as failed."""
        schedule = self.schedules.get(schedule_id)
        if not schedule:
            raise ValueError(f"Schedule {schedule_id} not found")

        schedule.status = "failed"
        schedule.error = error
        self.save()
        return schedule

    def deliver_due(self, as_of: Optional[str] = None, *, drafts: Mapping[str, DraftItem]) -> List[ScheduleRecord]:
        """Mark every due, still-approved schedule as posted. Nothing is sent.

        Stale schedules (revision no longer approved) are failed first, never posted.
        ``as_of`` is an ISO-8601 datetime (default: now). Returns the records that were marked;
        their drafts become ``delivered`` (the caller saves the queue).
        """
        as_of_dt = datetime.now(timezone.utc) if as_of is None else parse_utc(normalize_utc(as_of))
        self.cancel_stale(drafts)
        delivered = []

        for schedule in self.list_schedules(status="scheduled"):
            # An unreadable time (hand-edited file) is left pending, not guessed.
            scheduled_for_dt = parse_utc(schedule.scheduled_for)
            if scheduled_for_dt is not None and scheduled_for_dt <= as_of_dt:
                self._tick_off(schedule, drafts[schedule.draft_id], None)
                delivered.append(schedule)

        if delivered:
            self.save()

        return delivered

    def remove_for_drafts(self, draft_ids) -> int:
        """Delete every schedule of these drafts and save; returns how many were removed."""
        ids = set(draft_ids)
        doomed = [sid for sid, record in self.schedules.items() if record.draft_id in ids]
        for sid in doomed:
            del self.schedules[sid]
        if doomed:
            self.save()
        return len(doomed)

    def list_schedules(self, channel: Optional[str] = None, status: Optional[str] = None) -> List[ScheduleRecord]:
        """List schedules with optional filters."""
        result = list(self.schedules.values())
        if channel:
            result = [s for s in result if s.channel == channel]
        if status:
            result = [s for s in result if s.status == status]
        return result

    def reschedule(
        self,
        schedule_id: str,
        new_scheduled_for: str,
        allow_past: bool = False,
        *,
        drafts: Mapping[str, DraftItem],
    ) -> ScheduleRecord:
        """Move an undelivered schedule to a new ISO-8601 UTC datetime.

        Refused when the scheduled revision is no longer approved, so a failed stale
        record cannot be brought back to life. A record revived after its revision was
        approved again makes the draft ``scheduled`` again (the caller saves the queue).
        """
        schedule = self.schedules.get(schedule_id)
        if not schedule:
            raise ValueError(f"Schedule {schedule_id} not found")
        if schedule.status == "delivered":
            raise RefusedError(f"Schedule {schedule_id} is already delivered and cannot be rescheduled")
        draft = drafts.get(schedule.draft_id)
        if is_stale(schedule, draft):
            raise RefusedError(
                f"Schedule {schedule_id}: draft {schedule.draft_id} v{schedule.revision} is no longer "
                "approved. Approve the current revision and schedule it again."
            )

        if schedule.status != "scheduled":
            if draft.status == "delivered":
                raise RefusedError(f"Draft {schedule.draft_id} is already marked posted; schedule a new revision instead")
            self._refuse_second_open(schedule.draft_id, schedule.revision)
        schedule.scheduled_for = _plan_time(new_scheduled_for, allow_past)
        schedule.status = "scheduled"
        schedule.error = None
        if draft.status == "approved":
            draft.status = "scheduled"
        self.save()
        return schedule

    def export_ics(self, path: str | Path) -> Path:
        """Export schedules as an RFC 5545 iCalendar (.ics) file."""
        target = refuse_data_file(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        # Bytes, not write_text: text mode on Windows would turn CRLF into CR CR LF.
        target.write_bytes(format_schedules_ics(self.list_schedules()).encode("utf-8"))
        return target

    def export_csv(self, path: str | Path) -> Path:
        """Export the schedule to a CSV file (cells neutralised against formula injection)."""
        target = refuse_data_file(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        fieldnames = [
            "schedule_id",
            "draft_id",
            "channel",
            "revision",
            "scheduled_for",
            "adapter",
            "status",
            "delivered_at",
            "receipt",
            "error",
        ]
        with open(target, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for schedule in self.schedules.values():
                writer.writerow({k: csv_safe(v) for k, v in schedule.to_dict().items()})
        return target

    def export_json(self, path: str | Path) -> Path:
        """Export the schedule to a JSON file."""
        target = refuse_data_file(path)
        write_json_atomic(target, {"schedules": [s.to_dict() for s in self.schedules.values()]})
        return target

    def check_unchanged(self) -> None:
        """Raise StaleFileError if another program changed the schedule file since it was loaded."""
        guard_unchanged(self.workspace_path, self._stamp)

    def save(self) -> None:
        """Save schedules to workspace file."""
        self.check_unchanged()
        write_json_atomic(
            self.workspace_path,
            {"schedules": {sid: schedule.to_dict() for sid, schedule in self.schedules.items()}},
        )
        self._stamp = file_stamp(self.workspace_path)

    def load(self) -> None:
        """Load schedules from workspace file."""
        self._stamp = file_stamp(self.workspace_path)
        if not self.workspace_path.exists():
            self.schedules = {}
            return
        data = read_json(self.workspace_path)
        try:
            self.schedules = {
                sid: ScheduleRecord.from_dict(schedule_data)
                for sid, schedule_data in data.get("schedules", {}).items()
            }
        except (AttributeError, TypeError) as exc:
            raise ValueError(
                f"{self.workspace_path} is not a PlumbStudio schedule file ({exc})."
            ) from exc


def csv_safe(value: object) -> object:
    """Prefix text a spreadsheet would run as a formula (=, +, -, @, also after leading whitespace)."""
    if isinstance(value, str) and (value.lstrip()[:1] in ("=", "+", "-", "@") or value[:1] in ("\t", "\r")):
        return "'" + value
    return value


def _ics_text(value: object) -> str:
    """Escape a TEXT value per RFC 5545 and drop control characters that could start a new line."""
    text = "".join(ch for ch in str(value).replace("\r\n", "\n").replace("\r", "\n") if ch == "\n" or ch >= " ")
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", "\\n")
    )


def _ics_token(value: object) -> str:
    """Reduce an id to characters that are safe in a UID."""
    return "".join(ch for ch in str(value) if ch.isalnum() or ch in "-_") or "unknown"


def _ics_fold(line: str) -> str:
    """Fold a content line at 75 octets (RFC 5545 3.1) without splitting a character."""
    parts, current, size = [], "", 0
    for ch in line:
        width = len(ch.encode("utf-8"))
        if size + width > 75:
            parts.append(current)
            current, size = " ", 1
        current += ch
        size += width
    parts.append(current)
    return "\r\n".join(parts)


def format_schedules_ics(schedules: List[ScheduleRecord]) -> str:
    """Format ScheduleRecord items as an RFC 5545 iCalendar string."""
    now_stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Plumbnote//PlumbStudio//EN",
        "CALSCALE:GREGORIAN",
    ]
    for rec in schedules:
        start_dt = parse_utc(rec.scheduled_for)
        if start_dt is None:  # never invent a date for an unreadable record
            continue
        end_dt = start_dt + timedelta(minutes=30)
        summary = _ics_text(f"[PlumbStudio] Post {rec.channel} draft {rec.draft_id} (v{rec.revision})")
        desc = _ics_text(
            f"Reminder to publish this approved copy yourself; PlumbStudio does not post it. "
            f"Status: {status_label(rec.status)} | Schedule ID: {rec.schedule_id}"
        )
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{_ics_token(rec.schedule_id)}@plumbstudio.plumbnote.com",
                f"DTSTAMP:{now_stamp}",
                f"DTSTART:{start_dt.strftime('%Y%m%dT%H%M%SZ')}",
                f"DTEND:{end_dt.strftime('%Y%m%dT%H%M%SZ')}",
                f"SUMMARY:{summary}",
                f"DESCRIPTION:{desc}",
                f"STATUS:{'CONFIRMED' if rec.status in ('scheduled', 'delivered') else 'CANCELLED'}",
                "END:VEVENT",
            ]
        )
    lines.append("END:VCALENDAR")
    return "\r\n".join(_ics_fold(line) for line in lines) + "\r\n"