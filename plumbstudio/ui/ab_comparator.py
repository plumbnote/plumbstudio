"""Side-by-side A/B Copy Variant comparator & scoring widget."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from plumbstudio.ab_variants import compare_ab_variants
from plumbstudio.models import Brief


class ABVariantComparatorWidget(QWidget):
    """Compare Variant A vs Variant B side-by-side and promote the winner."""

    promote_requested = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._channel = "Email"
        self._brief: Optional[Brief] = None
        self._last_winner = "Tie"
        self._context_key: Optional[str] = None
        self.setObjectName("abVariantComparator")
        self.setAccessibleName("A/B copy variant comparator")

        self.variant_a_edit = QPlainTextEdit()
        self.variant_a_edit.setObjectName("abVariantAEdit")
        self.variant_a_edit.setAccessibleName("Variant A copy")
        self.variant_a_edit.setPlaceholderText("Paste or load Variant A copy…")

        self.variant_b_edit = QPlainTextEdit()
        self.variant_b_edit.setObjectName("abVariantBEdit")
        self.variant_b_edit.setAccessibleName("Variant B copy")
        self.variant_b_edit.setPlaceholderText("Write an alternative Variant B copy…")

        self.score_a_label = QLabel("Variant A: 0/100")
        self.score_a_label.setObjectName("abScoreALabel")
        self.score_a_label.setWordWrap(True)

        self.score_b_label = QLabel("Variant B: 0/100")
        self.score_b_label.setObjectName("abScoreBLabel")
        self.score_b_label.setWordWrap(True)

        self.winner_label = QLabel("Tie (0 vs 0)")
        self.winner_label.setObjectName("statusPill")
        self.winner_label.setAccessibleName("A/B variant comparison winner")

        self.compare_btn = QPushButton("Compare && Score")
        self.compare_btn.setProperty("secondary", True)
        self.compare_btn.setObjectName("abCompareBtn")
        self.promote_winner_btn = QPushButton("Promote Winner to Editor")
        self.promote_winner_btn.setObjectName("abPromoteWinnerBtn")

        col_a = QVBoxLayout()
        col_a.addWidget(QLabel("Variant A"))
        col_a.addWidget(self.variant_a_edit, 1)
        col_a.addWidget(self.score_a_label)

        col_b = QVBoxLayout()
        col_b.addWidget(QLabel("Variant B"))
        col_b.addWidget(self.variant_b_edit, 1)
        col_b.addWidget(self.score_b_label)

        cols = QHBoxLayout()
        cols.addLayout(col_a, 1)
        cols.addLayout(col_b, 1)

        footer = QHBoxLayout()
        footer.addWidget(self.winner_label)
        footer.addStretch()
        footer.addWidget(self.compare_btn)
        footer.addWidget(self.promote_winner_btn)

        layout = QVBoxLayout(self)
        layout.addLayout(cols, 1)
        layout.addLayout(footer)

        self.compare_btn.clicked.connect(lambda _c=False: self.compare_now())
        self.promote_winner_btn.clicked.connect(lambda _c=False: self.promote_winner())
        self.variant_a_edit.textChanged.connect(self.compare_now)
        self.variant_b_edit.textChanged.connect(self.compare_now)

    def set_context(
        self,
        channel: str,
        brief: Optional[Brief],
        current_body: str = "",
        context_key: Optional[str] = None,
    ) -> None:
        """Bind the comparator to a draft.

        When ``context_key`` (normally the draft id) changes, both variants are
        reset so a winner from one draft can never be promoted into another.
        """
        if context_key is not None and context_key != self._context_key:
            self._context_key = context_key
            self.variant_a_edit.blockSignals(True)
            self.variant_b_edit.blockSignals(True)
            self.variant_a_edit.setPlainText(current_body or "")
            self.variant_b_edit.clear()
            self.variant_a_edit.blockSignals(False)
            self.variant_b_edit.blockSignals(False)
        elif current_body and not self.variant_a_edit.toPlainText().strip():
            self.variant_a_edit.setPlainText(current_body)
        self._channel = channel or "Email"
        self._brief = brief
        self.compare_now()

    def compare_now(self) -> str:
        score_a, score_b, winner, summary = compare_ab_variants(
            self.variant_a_edit.toPlainText(),
            self.variant_b_edit.toPlainText(),
            channel=self._channel,
            brief=self._brief,
        )
        self._last_winner = winner
        self.score_a_label.setText(score_a.summary())
        self.score_b_label.setText(score_b.summary())
        self.winner_label.setText(summary)
        return winner

    def promote_winner(self) -> str:
        winner = self.compare_now()
        chosen = (
            self.variant_b_edit.toPlainText()
            if winner == "B"
            else self.variant_a_edit.toPlainText()
        )
        if chosen.strip():
            self.promote_requested.emit(chosen)
        return winner
