"""Campaign readiness scorecard and channel coverage analytics."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, List, Optional, Sequence

from .generator import DEFAULT_CHANNELS
from .models import DraftItem, ScheduleRecord


@dataclass
class CampaignScorecard:
    """Summary metrics describing how ready a campaign is to ship."""

    total_drafts: int = 0
    approved_count: int = 0
    scheduled_count: int = 0
    delivered_count: int = 0
    awaiting_review_count: int = 0
    changes_requested_count: int = 0
    passing_checks: int = 0
    total_checks: int = 0
    covered_channels: List[str] = field(default_factory=list)
    missing_channels: List[str] = field(default_factory=list)
    compliance_pct: float = 0.0
    channel_coverage_pct: float = 0.0
    readiness_score: int = 0
    readiness_label: str = "Empty"


def compute_campaign_scorecard(
    drafts: Iterable[DraftItem],
    schedules: Optional[Iterable[ScheduleRecord]] = None,
    expected_channels: Optional[Sequence[str]] = None,
) -> CampaignScorecard:
    """Compute campaign readiness score, compliance rate, and channel coverage."""
    draft_list = list(drafts)
    schedule_list = list(schedules or [])
    channels_target = list(expected_channels or DEFAULT_CHANNELS)

    if not draft_list:
        return CampaignScorecard(
            missing_channels=channels_target,
            readiness_label="Empty",
        )

    approved = sum(1 for d in draft_list if d.status in ("approved", "scheduled", "delivered"))
    scheduled = sum(1 for d in draft_list if d.status in ("scheduled", "delivered"))
    delivered = sum(1 for d in draft_list if d.status == "delivered")
    awaiting = sum(1 for d in draft_list if d.status == "awaiting_review")
    changes = sum(1 for d in draft_list if d.status == "changes_requested")

    # Also reflect schedules table if a draft has an active schedule record
    scheduled_draft_ids = {s.draft_id for s in schedule_list if s.status in ("scheduled", "delivered")}
    scheduled = max(scheduled, sum(1 for d in draft_list if d.draft_id in scheduled_draft_ids))

    passing_checks = 0
    total_checks = 0
    for d in draft_list:
        rev = d.latest_revision
        if rev:
            for chk in rev.checks:
                total_checks += 1
                if chk.passed:
                    passing_checks += 1

    present = {d.channel for d in draft_list}
    covered = [ch for ch in channels_target if ch in present]
    missing = [ch for ch in channels_target if ch not in present]

    compliance_pct = (passing_checks / total_checks * 100.0) if total_checks else 100.0
    coverage_pct = (len(covered) / len(channels_target) * 100.0) if channels_target else 100.0
    approval_pct = (approved / len(draft_list) * 100.0) if draft_list else 0.0

    # Weighted readiness: 45% approval progress, 35% guideline compliance, 20% channel coverage
    readiness = int(round(0.45 * approval_pct + 0.35 * compliance_pct + 0.20 * coverage_pct))
    readiness = max(0, min(100, readiness))

    if changes > 0 or compliance_pct < 80.0:
        label = "Needs Attention"
    elif readiness >= 85 and awaiting == 0:
        label = "Ready to Ship"
    else:
        label = "In Review"

    return CampaignScorecard(
        total_drafts=len(draft_list),
        approved_count=approved,
        scheduled_count=scheduled,
        delivered_count=delivered,
        awaiting_review_count=awaiting,
        changes_requested_count=changes,
        passing_checks=passing_checks,
        total_checks=total_checks,
        covered_channels=covered,
        missing_channels=missing,
        compliance_pct=compliance_pct,
        channel_coverage_pct=coverage_pct,
        readiness_score=readiness,
        readiness_label=label,
    )
