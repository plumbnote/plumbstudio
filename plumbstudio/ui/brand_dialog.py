"""Create or edit a brand profile: who the copy is for, and the rules every draft is checked against."""

from __future__ import annotations

from dataclasses import replace
from typing import Dict, List, Optional

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from plumbstudio.generator import DEFAULT_CHANNELS
from plumbstudio.models import BrandProfile


def _lines(text: str, commas: bool = False) -> List[str]:
    if commas:
        text = text.replace(",", "\n")
    return [part.strip() for part in text.splitlines() if part.strip()]


class BrandProfileDialog(QDialog):
    """Company name is required; everything else is optional and can be changed later."""

    def __init__(self, brand: Optional[BrandProfile] = None, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._brand = brand or BrandProfile(default_channels=["Email", "Social"])
        self.setWindowTitle("Edit brand" if brand else "Create your brand")
        self.setObjectName("brandProfileDialog")
        self.setAccessibleName(self.windowTitle())
        self.resize(560, 0)

        b = self._brand
        self.name_input = QLineEdit(b.name)
        self.name_input.setObjectName("brandName")
        self.name_input.setPlaceholderText("e.g. Brightwell Supply Co.")
        self.website_input = QLineEdit(b.website)
        self.website_input.setObjectName("brandWebsite")
        self.website_input.setPlaceholderText("https://")
        self.products_input = QPlainTextEdit("\n".join(b.products))
        self.products_input.setObjectName("brandProducts")
        self.products_input.setPlaceholderText("One product per line")
        self.voice_input = QLineEdit(b.voice)
        self.voice_input.setObjectName("brandVoice")
        self.voice_input.setPlaceholderText("e.g. Practical and direct, British spelling")
        self.guidelines_input = QPlainTextEdit(b.editorial_guidelines)
        self.guidelines_input.setObjectName("brandGuidelines")
        self.banned_input = QPlainTextEdit("\n".join(b.banned_terms))
        self.banned_input.setObjectName("brandBannedTerms")
        self.banned_input.setPlaceholderText("Comma or newline separated, e.g. best-in-class")
        for editor in (self.products_input, self.guidelines_input, self.banned_input):
            editor.setTabChangesFocus(True)
            editor.setMaximumHeight(80)
        self.channel_checks: Dict[str, QCheckBox] = {}
        channels = QHBoxLayout()
        for channel in DEFAULT_CHANNELS:
            check = QCheckBox(channel)
            check.setObjectName(f"brandChannel{channel}")
            check.setChecked(channel in b.default_channels)
            self.channel_checks[channel] = check
            channels.addWidget(check)
        channels.addStretch()

        intro = QLabel(
            "Briefs and drafts belong to the brand selected in the sidebar. Its voice, guidelines and "
            "banned terms fill each new brief, and every draft is checked against them."
        )
        intro.setWordWrap(True)
        intro.setProperty("role", "muted")
        form = QFormLayout()
        form.addRow("Company name *", self.name_input)
        form.addRow("Website", self.website_input)
        form.addRow("Products", self.products_input)
        form.addRow("Tone / voice", self.voice_input)
        form.addRow("Editorial guidelines", self.guidelines_input)
        form.addRow("Banned terms", self.banned_input)
        form.addRow("Default channels", channels)

        self.buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self.name_input.textChanged.connect(self._update_save)
        layout = QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addLayout(form)
        layout.addWidget(self.buttons)
        self._update_save()

    def _update_save(self) -> None:
        self.buttons.button(QDialogButtonBox.Save).setEnabled(bool(self.name_input.text().strip()))

    def profile(self) -> BrandProfile:
        """The edited brand; its id (and demo flag) are kept."""
        return replace(
            self._brand,
            name=self.name_input.text().strip(),
            website=self.website_input.text().strip(),
            products=_lines(self.products_input.toPlainText()),
            voice=self.voice_input.text().strip(),
            editorial_guidelines=self.guidelines_input.toPlainText().strip(),
            banned_terms=_lines(self.banned_input.toPlainText(), commas=True),
            default_channels=[c for c, check in self.channel_checks.items() if check.isChecked()],
        )
