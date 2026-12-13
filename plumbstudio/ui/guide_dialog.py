"""The in-app guide (the ? key): guided tours that switch the window to the screen they describe."""

from typing import Callable, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from plumbstudio.guide import TOURS


class GuideDialog(QDialog):
    """Pick a tour on the left; Back/Next walk its steps while the main window shows that screen."""

    def __init__(self, show_page: Callable[[int], None], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("PlumbStudio guide")
        self.setAccessibleName("PlumbStudio guide")
        self.setObjectName("guideDialog")
        self.setModal(False)  # the user follows the tour in the window behind it
        self.resize(680, 340)
        self._show_page = show_page
        self._navigate = False  # opening the guide never moves the window; stepping through a tour does
        self.tour_index = 0
        self.step_index = 0

        self.tour_list = QListWidget()
        self.tour_list.setAccessibleName("Guided tours")
        self.tour_list.addItems([tour.title for tour in TOURS])
        self.tour_list.setFixedWidth(208)
        self.tour_list.setWordWrap(True)
        self.tour_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.progress = QLabel()
        self.progress.setProperty("role", "muted")
        self.step_title = QLabel()
        self.step_title.setObjectName("guideStepTitle")
        self.step_title.setProperty("role", "emptyTitle")  # the shared subhead: 15 px, semibold
        self.step_text = QLabel()
        self.step_text.setProperty("role", "cardBody")
        self.step_text.setWordWrap(True)
        self.step_text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.cli_text = QLabel()
        self.cli_text.setProperty("role", "mono")
        self.cli_text.setWordWrap(True)
        self.cli_text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.back_btn = QPushButton("Back")
        self.next_btn = QPushButton("Next")
        self.next_btn.setDefault(True)
        self.next_btn.setProperty("variant", "primary")
        close_btn = QPushButton("Close")
        close_btn.setProperty("variant", "ghost")

        buttons = QHBoxLayout()
        buttons.addWidget(self.progress)
        buttons.addStretch(1)
        for button in (self.back_btn, self.next_btn, close_btn):
            buttons.addWidget(button)
        right = QVBoxLayout()
        right.setSpacing(8)
        right.setContentsMargins(8, 4, 4, 0)
        for widget in (self.step_title, self.step_text, self.cli_text):
            right.addWidget(widget)
        right.addStretch(1)
        right.addLayout(buttons)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(16)
        layout.addWidget(self.tour_list)
        layout.addLayout(right, 1)

        self.tour_list.currentRowChanged.connect(self.start_tour)
        self.back_btn.clicked.connect(lambda: self.go(-1))
        self.next_btn.clicked.connect(lambda: self.go(1))
        close_btn.clicked.connect(self.close)
        self.tour_list.setCurrentRow(0)
        self._navigate = True

    def open_at_page(self, page: int) -> None:
        """Show the tour about ``page`` (the screen the user is on), without switching screens."""
        index = next((i for i, tour in enumerate(TOURS) if tour.page == page), 0)
        self._navigate = False
        try:
            if self.tour_list.currentRow() == index:
                self.start_tour(index)
            else:
                self.tour_list.setCurrentRow(index)
        finally:
            self._navigate = True

    def start_tour(self, index: int) -> None:
        if self.tour_list.currentRow() != index:
            self.tour_list.setCurrentRow(index)  # selecting the row starts the tour
            return
        if 0 <= index < len(TOURS):
            self.tour_index, self.step_index = index, 0
            self._render()

    def go(self, delta: int) -> None:
        steps = TOURS[self.tour_index].steps
        target = self.step_index + delta
        if target >= len(steps) and self.tour_index + 1 < len(TOURS):
            self.tour_list.setCurrentRow(self.tour_index + 1)  # Next on the last step: the next tour
            return
        self.step_index = max(0, min(target, len(steps) - 1))
        self._render()

    def _render(self) -> None:
        tour = TOURS[self.tour_index]
        step = tour.steps[self.step_index]
        if self._navigate:
            self._show_page(tour.page)
        self.progress.setText(f"Step {self.step_index + 1} of {len(tour.steps)}")
        self.step_title.setText(step.title)
        self.step_text.setText(step.text)
        self.cli_text.setText(f"$ {step.cli}" if step.cli else "")
        self.cli_text.setToolTip("The same step from the command line" if step.cli else "")
        self.back_btn.setEnabled(self.step_index > 0)
        last = self.step_index == len(tour.steps) - 1
        self.next_btn.setEnabled(not (last and self.tour_index == len(TOURS) - 1))
        self.next_btn.setText("Next tour" if last else "Next")
