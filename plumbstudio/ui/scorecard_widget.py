"""Campaign Readiness Scorecard & Channel Coverage summary widget."""

from __future__ import annotations

from typing import Iterable, Optional

from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

from plumbstudio.generator import DEFAULT_CHANNELS
from plumbstudio.models import DraftItem, ScheduleRecord
from plumbstudio.scorecard import CampaignScorecard, compute_campaign_scorecard
from plumbstudio.ui.theme import set_badge


class CampaignScorecardWidget(QFrame):
    """Compact header widget summarizing campaign readiness and channel coverage."""

    def __init__(
        self,
        theme_mode: str = "dark",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._theme_mode = theme_mode
        self._last_scorecard = CampaignScorecard()
        self.setObjectName("campaignScorecard")
        self.setAccessibleName("Campaign readiness scorecard")

        self.readiness_pill = QLabel("Readiness: 0% · Empty")
        self.readiness_pill.setAccessibleName("Campaign readiness status")

        self.progress_bar = QProgressBar()
        self.progress_bar.setObjectName("scorecardProgressBar")
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setMaximumHeight(8)
        self.progress_bar.setMinimumWidth(140)

        self.metrics_label = QLabel("0 drafts · 0 approved · 0 scheduled · Checks: 0/0")
        self.metrics_label.setProperty("role", "muted")
        self.metrics_label.setWordWrap(True)
        self.coverage_label = QLabel("Channel coverage: none")
        self.coverage_label.setProperty("role", "muted")
        self.coverage_label.setWordWrap(True)

        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.addWidget(self.readiness_pill)
        top_row.addWidget(self.progress_bar)
        top_row.addWidget(self.metrics_label, 1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(4)
        layout.addLayout(top_row)
        layout.addWidget(self.coverage_label)
        self._apply_pill_style()

    @property
    def scorecard(self) -> CampaignScorecard:
        return self._last_scorecard

    def set_theme_mode(self, mode: str) -> None:
        self._theme_mode = mode
        self._apply_pill_style()

    def update_scorecard(
        self,
        drafts: Iterable[DraftItem],
        schedules: Optional[Iterable[ScheduleRecord]] = None,
    ) -> CampaignScorecard:
        sc = compute_campaign_scorecard(drafts, schedules=schedules)
        self._last_scorecard = sc
        self.readiness_pill.setText(
            f"Readiness: {sc.readiness_score}% · {sc.readiness_label}"
        )
        self.progress_bar.setValue(sc.readiness_score)
        self.metrics_label.setText(
            f"{sc.total_drafts} drafts · {sc.approved_count} approved · "
            f"{sc.scheduled_count} scheduled · {sc.delivered_count} marked posted · "
            f"Checks: {sc.passing_checks}/{sc.total_checks} ({sc.compliance_pct:.0f}%)"
        )
        badges = [
            f"{ch} ✓" if ch in sc.covered_channels else f"{ch} ○"
            for ch in DEFAULT_CHANNELS
        ]
        self.coverage_label.setText(
            f"Channel coverage ({sc.channel_coverage_pct:.0f}%): " + "  ".join(badges)
        )
        self._apply_pill_style()
        return sc

    def _apply_pill_style(self) -> None:
        label = self._last_scorecard.readiness_label
        tone = {"Ready to Ship": "success", "Needs Attention": "warning"}.get(label, "neutral")
        set_badge(self.readiness_pill, tone)
