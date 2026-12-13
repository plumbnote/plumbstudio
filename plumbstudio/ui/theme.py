"""PlumbStudio's theme: the shared Plumbnote design system with PlumbStudio's accent.

Tokens, stylesheet, fonts and icons live in ``plumbnote_common`` so every Plumb app looks the
same (see its DESIGN.md). This module binds them to PlumbStudio (app id, accent), adds the few
rules for widgets the shared vocabulary does not cover, and keeps the names the GUI already uses.
"""

from __future__ import annotations

from typing import Dict, Literal, Optional

from PySide6.QtWidgets import QWidget
from plumbnote_common import design
from plumbnote_common.design import Palette
from plumbnote_common.qt import _qpalette  # shortcut: private, until apply_theme takes an accent
from plumbnote_common.qt import build_stylesheet as _shared_stylesheet
from plumbnote_common.qt import resolve_theme

ThemeMode = Literal["dark", "light", "system"]

APP_ID = "plumbstudio"
THEMES = design.THEMES
# The lilac of the app tile (icons.app_icon). The light value is the same hue, deepened so that
# accent text on white and white text on the accent both pass WCAG AA (tests check it).
# The founder can change both here.
ACCENT = {"dark": "#d5a8f4", "light": "#8e30cf"}


def normalize_theme(name: Optional[str]) -> str:
    """A stored preference: "dark", "light" or "system"; anything else is "dark"."""
    value = str(name or "").strip().lower()
    return value if value in THEMES else "dark"


def get_tokens(mode: Optional[str] = "dark") -> Palette:
    """The palette for a theme preference ("system" follows the OS)."""
    resolved = resolve_theme(normalize_theme(mode))
    return design.palette(resolved, APP_ID, accent=ACCENT[resolved])


_EXTRA = """
QLabel, QCheckBox, QRadioButton {{ background: transparent; }}
QListWidget#navList {{ background: transparent; border: none; outline: 0; }}
QListWidget#navList::item {{
    color: {text_secondary}; padding: 6px 10px; margin: 1px 0; border: none; border-radius: 6px;
}}
QListWidget#navList::item:hover {{ background-color: {bg_surface_hover}; color: {text_primary}; }}
QListWidget#navList::item:selected {{ background-color: {accent_soft}; color: {text_primary}; }}
QMenuBar {{ background-color: {bg_sidebar}; border-bottom: 1px solid {border_subtle}; }}
QMenuBar::item {{ background: transparent; padding: 4px 10px; border-radius: 4px; }}
QMenuBar::item:selected {{ background-color: {bg_surface_hover}; }}
QStatusBar {{ background-color: {bg_sidebar}; border-top: 1px solid {border_subtle}; color: {text_muted}; }}
QStatusBar::item {{ border: none; }}
QGroupBox {{
    background-color: {bg_surface}; border: 1px solid {border_subtle}; border-radius: 8px;
    margin-top: 22px; padding: 12px 8px 8px 8px; font-weight: 600;
}}
QGroupBox::title {{ subcontrol-origin: margin; left: 2px; top: 2px; padding: 0 2px; color: {text_primary}; }}
QTabWidget::pane {{ border: 1px solid {border_subtle}; border-radius: 8px; background-color: {bg_surface}; top: -1px; }}
QTabBar::tab {{
    background: transparent; color: {text_muted}; padding: 6px 12px; border: none;
    border-bottom: 2px solid transparent;
}}
QTabBar::tab:hover {{ color: {text_primary}; }}
QTabBar::tab:selected {{ color: {text_primary}; border-bottom: 2px solid {accent}; }}
QDateTimeEdit, QSpinBox {{
    background-color: {bg_input}; color: {text_primary};
    border: 1px solid {border_default}; border-radius: 6px; padding: 5px 9px;
}}
QDateTimeEdit:focus {{ border-color: {accent}; }}
QDateTimeEdit::drop-down {{ border: none; width: 22px; }}
QCalendarWidget QWidget#qt_calendar_navigationbar {{ background-color: {bg_surface}; }}
QCalendarWidget QToolButton {{ background: transparent; border: none; color: {text_primary}; font-weight: 600; }}
QCalendarWidget QAbstractItemView {{
    background-color: {bg_surface}; color: {text_primary}; border: none;
    selection-background-color: {accent}; selection-color: {text_on_accent};
}}
QListWidget::indicator, QTableWidget::indicator {{
    width: 14px; height: 14px; border-radius: 4px; border: 1px solid {border_strong}; background: {bg_input};
}}
QListWidget::indicator:checked, QTableWidget::indicator:checked {{ background: {accent}; border-color: {accent}; }}
QSplitter::handle:hover {{ background-color: {border_default}; }}
QDialog#guideDialog QListWidget {{ background-color: {bg_sidebar}; }}
"""


def build_stylesheet(mode: Optional[str] = "dark") -> str:
    """The application QSS for a theme preference: the shared sheet plus PlumbStudio's widgets."""
    t = get_tokens(mode)
    return _shared_stylesheet(t) + _EXTRA.format(**t.__dict__)


def status_pill_colors(mode: Optional[str]) -> Dict[str, str]:
    """Soft status tints (PASS/FAIL, workflow states) for text formats and table cells."""
    t = get_tokens(mode)
    return {
        "pass_bg": t.success_soft, "pass_fg": t.success,
        "fail_bg": t.danger_soft, "fail_fg": t.danger,
        "neutral_bg": t.neutral_soft, "neutral_fg": t.neutral,
        "accent_bg": t.info_soft, "accent_fg": t.accent,
    }


def set_badge(label: QWidget, tone: str) -> None:
    """Show ``label`` as a shared status badge: success, warning, danger, info or neutral."""
    label.setProperty("badge", True)
    label.setProperty("badgeTone", tone)
    label.style().unpolish(label)
    label.style().polish(label)


def apply_theme(app, mode: Optional[str]) -> str:
    """Style the whole application; returns the resolved theme ("dark" or "light").

    Call it before the window exists when you can: restyling a built window costs ~100 ms.
    """
    # Replacing the style repolishes every widget, so only do it once.
    if not app.property("plumbstudioStyled"):
        app.setStyle("Fusion")
        app.setProperty("plumbstudioStyled", True)
    t = get_tokens(mode)
    app.setPalette(_qpalette(t))
    app.setStyleSheet(build_stylesheet(mode))
    return t.name
