"""Scheduling adapters for delivering approved drafts."""

from __future__ import annotations

import csv
import json
from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional, Dict, Any, Union

from .models import DraftItem, ScheduleRecord
from .queue import EditorialQueue


class SchedulingAdapter(ABC):
    """Abstract base class for scheduling adapters."""

    @abstractmethod
    def schedule(self, draft: DraftItem, scheduled_for: str) -> ScheduleRecord:
        """Schedule a draft for delivery."""
        pass

    @abstractmethod
    def mark_delivered(self, schedule_id: str, receipt: Optional[str] = None) -> ScheduleRecord:
        """Mark a scheduled item as delivered."""
        pass

    @abstractmethod
    def mark_failed(self, schedule_id: str, error: str) -> ScheduleRecord:
        """Mark a scheduled item as failed."""
        pass

    @abstractmethod
    def deliver_due(self, as_of: Optional[str] = None) -> List[ScheduleRecord]:
        """Deliver all due schedules."""
        pass

    @abstractmethod
    def list_schedules(self, channel: Optional[str] = None, status: Optional[str] = None) -> List[ScheduleRecord]:
        """List schedules with optional filters."""
        pass


class LocalSchedulingAdapter(SchedulingAdapter):
    """Local JSON-backed scheduling adapter."""

    def __init__(self, workspace_path: Optional[str] = None):
        self.workspace_path = Path(workspace_path or ".plumbstudio/schedules.json")
        self.workspace_path.parent.mkdir(parents=True, exist_ok=True)
        self.schedules: Dict[str, ScheduleRecord] = {}
        self.load()

    def _validate_draft_approved(self, draft: DraftItem) -> None:
        """Validate that a draft is approved and the latest revision is the approved revision."""
        if draft.status != "approved":
            raise ValueError(f"Draft {draft.draft_id} is not approved (status: {draft.status})")

        if draft.approved_revision is None:
            raise ValueError(f"Draft {draft.draft_id} has no approved revision")

        latest_revision = draft.latest_revision
        if latest_revision is None:
            raise ValueError(f"Draft {draft.draft_id} has no revisions")

        if latest_revision.version != draft.approved_revision:
            raise ValueError(
                f"Draft {draft.draft_id} latest revision ({latest_revision.version}) "
                f"does not match approved revision ({draft.approved_revision})"
            )

    def schedule(self, draft: DraftItem, scheduled_for: str) -> ScheduleRecord:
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

        latest_revision = draft.latest_revision
        if latest_revision is None:
            raise ValueError(f"Draft {draft.draft_id} has no revisions")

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

    def mark_delivered(self, schedule_id: str, receipt: Optional[str] = None) -> ScheduleRecord:
        """Mark a scheduled item as delivered."""
        schedule = self.schedules.get(schedule_id)
        if not schedule:
            raise ValueError(f"Schedule {schedule_id} not found")

        schedule.status = "delivered"
        schedule.delivered_at = datetime.utcnow().isoformat() + "Z"
        schedule.receipt = receipt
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

    def deliver_due(self, as_of: Optional[str] = None) -> List[ScheduleRecord]:
        """
        Deliver all schedules that are due.

        Args:
            as_of: ISO-8601 datetime string. Defaults to now.

        Returns:
            List of schedules that were delivered.
        """
        if as_of is None:
            as_of = datetime.utcnow().isoformat() + "Z"

        as_of_dt = datetime.fromisoformat(as_of.replace("Z", "+00:00"))
        delivered = []

        for schedule in self.schedules.values():
            if schedule.status != "scheduled":
                continue

            scheduled_for_dt = datetime.fromisoformat(schedule.scheduled_for.replace("Z", "+00:00"))
            if scheduled_for_dt <= as_of_dt:
                # Mark as delivered
                schedule.status = "delivered"
                schedule.delivered_at = datetime.utcnow().isoformat() + "Z"
                schedule.receipt = f"delivered_at_{schedule.delivered_at}"
                delivered.append(schedule)

        if delivered:
            self.save()

        return delivered

    def list_schedules(self, channel: Optional[str] = None, status: Optional[str] = None) -> List[ScheduleRecord]:
        """List schedules with optional filters."""
        result = list(self.schedules.values())
        if channel:
            result = [s for s in result if s.channel == channel]
        if status:
            result = [s for s in result if s.status == status]
        return result

    def reschedule(self, schedule_id: str, new_scheduled_for: str) -> ScheduleRecord:
        """Reschedule an undelivered schedule to a new ISO-8601 UTC datetime."""
        schedule = self.schedules.get(schedule_id)
        if not schedule:
            raise ValueError(f"Schedule {schedule_id} not found")
        if schedule.status == "delivered":
            raise ValueError(f"Schedule {schedule_id} is already delivered and cannot be rescheduled")

        # Validate ISO-8601 format
        datetime.fromisoformat(new_scheduled_for.replace("Z", "+00:00"))
        schedule.scheduled_for = new_scheduled_for
        schedule.status = "scheduled"
        schedule.error = None
        self.save()
        return schedule

    def export_ics(self, path: str | Path) -> Path:
        """Export schedules as an RFC 5545 iCalendar (.ics) file."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(format_schedules_ics(self.list_schedules()), encoding="utf-8")
        return target

    def export_csv(self, path: str | Path) -> Path:
        """Export schedule and delivery history to a CSV file."""
        target = Path(path)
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
                writer.writerow(schedule.to_dict())
        return target

    def export_json(self, path: str | Path) -> Path:
        """Export schedule and delivery history to a JSON file."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = {"schedules": [s.to_dict() for s in self.schedules.values()]}
        with open(target, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
        return target

    def save(self) -> None:
        """Save schedules to workspace file."""
        data = {
            "schedules": {sid: schedule.to_dict() for sid, schedule in self.schedules.items()}
        }
        with open(self.workspace_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    def load(self) -> None:
        """Load schedules from workspace file."""
        if not self.workspace_path.exists():
            self.schedules = {}
            return

        with open(self.workspace_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        self.schedules = {
            sid: ScheduleRecord.from_dict(schedule_data)
            for sid, schedule_data in data.get("schedules", {}).items()
        }


def _ics_escape(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", "\\n")
    )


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
        try:
            start_dt = datetime.fromisoformat(rec.scheduled_for.replace("Z", "+00:00")).astimezone(timezone.utc)
        except ValueError:
            start_dt = datetime.now(timezone.utc)
        end_dt = start_dt + timedelta(minutes=30)
        summary = _ics_escape(f"[PlumbStudio] {rec.channel} — Draft {rec.draft_id} (v{rec.revision})")
        desc = _ics_escape(f"Status: {rec.status} | Adapter: {rec.adapter} | Schedule ID: {rec.schedule_id}")
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{rec.schedule_id}@plumbstudio.plumbnote.com",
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
    return "\r\n".join(lines) + "\r\n"