"""Qt Style Sheets and theme helpers for PlumbStudio."""

from __future__ import annotations

from string import Template
from typing import Dict, Literal

from PySide6.QtGui import QColor, QPalette

ThemeMode = Literal["dark", "light"]

_THEMES: Dict[str, Dict[str, str]] = {
    "dark": {
        "window": "#1e1f24",
        "chrome": "#15161a",
        "chrome_border": "#2c2f36",
        "base": "#2a2c33",
        "border": "#3d4149",
        "text": "#e8eaed",
        "muted": "#9aa1ab",
        "disabled": "#6b7280",
        "header_bg": "#23252b",
        "header_fg": "#c5c9d0",
        "accent": "#2d6cdf",
        "accent_hover": "#3b7aef",
        "hover": "#343741",
    },
    "light": {
        "window": "#f5f6f8",
        "chrome": "#ffffff",
        "chrome_border": "#dde1e6",
        "base": "#ffffff",
        "border": "#c5cad3",
        "text": "#1a1d21",
        "muted": "#5b6470",
        "disabled": "#9ca3af",
        "header_bg": "#f0f2f5",
        "header_fg": "#4b5563",
        "accent": "#2563eb",
        "accent_hover": "#1d4ed8",
        "hover": "#eef1f5",
    },
}

_QSS = Template(
    """
QMainWindow, QWidget {
    background-color: $window;
    color: $text;
    font-family: "Segoe UI", sans-serif;
    font-size: 13px;
}
QLabel, QCheckBox {
    background: transparent;
}
QFrame#sidebar, QFrame#sidebar QLabel {
    background-color: $chrome;
}
QFrame#sidebar {
    border-right: 1px solid $chrome_border;
}
QLabel#appTitle {
    font-size: 18px;
    font-weight: 700;
}
QLabel#mutedLabel {
    color: $muted;
}
QListWidget#navList {
    background: transparent;
    border: none;
    outline: 0;
}
QListWidget#navList::item {
    padding: 10px 14px;
    border-radius: 8px;
    margin: 2px 8px;
}
QGroupBox {
    border: 1px solid $border;
    border-radius: 8px;
    margin-top: 18px;
    padding-top: 8px;
    font-weight: 600;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 4px;
}
QComboBox::drop-down, QDateTimeEdit::drop-down {
    border: none;
    width: 24px;
}
QScrollBar:vertical {
    background: transparent;
    width: 10px;
}
QScrollBar:horizontal {
    background: transparent;
    height: 10px;
}
QScrollBar::handle {
    background: $border;
    border-radius: 4px;
    min-height: 24px;
    min-width: 24px;
}
QScrollBar::add-line, QScrollBar::sub-line {
    width: 0;
    height: 0;
}
QScrollBar::add-page, QScrollBar::sub-page {
    background: transparent;
}
QLineEdit, QTextEdit, QPlainTextEdit, QDateTimeEdit, QComboBox {
    background-color: $base;
    border: 1px solid $border;
    border-radius: 6px;
    padding: 6px 8px;
    color: $text;
    selection-background-color: $accent;
}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus {
    border: 1px solid $accent;
}
QLineEdit:disabled, QTextEdit:disabled, QComboBox:disabled {
    color: $disabled;
}
QComboBox QAbstractItemView, QMenu {
    background-color: $base;
    color: $text;
    border: 1px solid $border;
    selection-background-color: $accent;
    selection-color: #ffffff;
}
QMenuBar::item:selected, QMenu::item:selected {
    background-color: $accent;
    color: #ffffff;
}
QPushButton {
    background-color: $accent;
    color: #ffffff;
    border: 1px solid $accent;
    border-radius: 6px;
    padding: 7px 14px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: $accent_hover;
}
QPushButton:focus {
    border: 1px solid $text;
}
QPushButton#secondaryButton, QPushButton[secondary="true"] {
    background-color: $base;
    border: 1px solid $border;
    color: $text;
}
QPushButton#secondaryButton:hover, QPushButton[secondary="true"]:hover {
    background-color: $hover;
}
QPushButton#secondaryButton:focus, QPushButton[secondary="true"]:focus {
    border: 1px solid $accent;
}
QPushButton:disabled, QPushButton#secondaryButton:disabled, QPushButton[secondary="true"]:disabled {
    background-color: $header_bg;
    border: 1px solid $border;
    color: $disabled;
}
QTableWidget, QListWidget {
    background-color: $base;
    border: 1px solid $border;
    border-radius: 6px;
    gridline-color: $border;
}
QListWidget::item {
    padding: 4px 6px;
}
QListWidget#draftList::item:selected, QListWidget#draftRevisionList::item:selected,
QListWidget#navList::item:selected, QTableWidget::item:selected {
    background-color: $accent;
    color: #ffffff;
}
QHeaderView::section {
    background-color: $header_bg;
    color: $header_fg;
    padding: 6px;
    border: none;
}
QTabWidget::pane {
    border: 1px solid $border;
    border-radius: 6px;
}
QTabBar::tab {
    background: transparent;
    padding: 6px 14px;
    color: $muted;
}
QTabBar::tab:selected {
    color: $text;
    border-bottom: 2px solid $accent;
}
QStatusBar {
    background-color: $chrome;
    border-top: 1px solid $chrome_border;
}
QCheckBox::indicator, QListWidget::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid $muted;
    background: $base;
}
QCheckBox::indicator:checked, QListWidget::indicator:checked {
    background: $accent;
    border-color: $accent;
}
QCheckBox:focus {
    color: $accent;
}
QToolTip {
    background-color: $base;
    color: $text;
    border: 1px solid $border;
}
QLabel#statusPill {
    border-radius: 10px;
    padding: 2px 10px;
    font-size: 11px;
    font-weight: 700;
}
"""
)

DARK_QSS = _QSS.substitute(_THEMES["dark"])
LIGHT_QSS = _QSS.substitute(_THEMES["light"])


def status_pill_colors(mode: ThemeMode) -> Dict[str, str]:
    """Foreground/background colors for PASS/FAIL and workflow status pills."""
    if mode == "dark":
        return {
            "pass_bg": "#1b4332",
            "pass_fg": "#95d5b2",
            "fail_bg": "#5c1a1a",
            "fail_fg": "#ffb4b4",
            "neutral_bg": "#2a2c33",
            "neutral_fg": "#c5c9d0",
            "accent_bg": "#1e3a5f",
            "accent_fg": "#93c5fd",
        }
    return {
        "pass_bg": "#d1fae5",
        "pass_fg": "#065f46",
        "fail_bg": "#fee2e2",
        "fail_fg": "#991b1b",
        "neutral_bg": "#e5e7eb",
        "neutral_fg": "#374151",
        "accent_bg": "#dbeafe",
        "accent_fg": "#1e40af",
    }


def _palette(mode: ThemeMode) -> QPalette:
    """Palette matching the QSS, so unstyled sub-controls follow the theme."""
    theme = _THEMES[mode]
    palette = QPalette()
    for role, key in (
        (QPalette.Window, "window"),
        (QPalette.WindowText, "text"),
        (QPalette.Base, "base"),
        (QPalette.AlternateBase, "window"),
        (QPalette.Text, "text"),
        (QPalette.Button, "base"),
        (QPalette.ButtonText, "text"),
        (QPalette.ToolTipBase, "base"),
        (QPalette.ToolTipText, "text"),
        (QPalette.PlaceholderText, "disabled"),
        (QPalette.Highlight, "accent"),
    ):
        palette.setColor(role, QColor(theme[key]))
    palette.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    for role in (QPalette.Text, QPalette.WindowText, QPalette.ButtonText):
        palette.setColor(QPalette.Disabled, role, QColor(theme["disabled"]))
    return palette


def apply_theme(app, mode: ThemeMode) -> None:
    """Apply the Fusion style, palette, and QSS theme to the QApplication."""
    # Replacing the style repolishes every widget, so only do it once.
    if not app.property("plumbstudioStyled"):
        app.setStyle("Fusion")
        app.setProperty("plumbstudioStyled", True)
    app.setPalette(_palette(mode))
    app.setStyleSheet(DARK_QSS if mode == "dark" else LIGHT_QSS)
