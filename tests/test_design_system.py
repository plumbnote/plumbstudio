"""The Plumbnote design system in PlumbStudio: accent, fonts, themes, shared components, layout."""

import os
import re
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
pytest.importorskip("plumbnote_common")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from plumbnote_common.design import contrast  # noqa: E402

from plumbstudio.settings_sync import load_shared_theme, save_shared_theme  # noqa: E402
from plumbstudio.ui import icons, theme  # noqa: E402

UI = Path(__file__).resolve().parents[1] / "plumbstudio" / "ui"


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def window(tmp_path, workspace="workspace.json"):
    from plumbstudio.ui.main_window import PlumbStudioMainWindow

    return PlumbStudioMainWindow(workspace_path=str(tmp_path / workspace), theme_mode="dark",
                                 settings_path=tmp_path / "settings.json", ui_state_path=tmp_path / "ui.ini")


@pytest.mark.parametrize("mode", ["dark", "light"])
def test_accent_is_the_tile_colour_and_passes_aa(mode):
    t = theme.get_tokens(mode)
    assert t.accent == theme.ACCENT[mode]
    assert contrast(t.text_on_accent, t.accent) >= 4.5    # text on a primary button
    assert contrast(t.accent, t.bg_surface) >= 4.5        # accent-coloured text and links
    assert contrast(t.accent, t.bg_window) >= 4.5


def test_dark_accent_is_the_app_tile(qapp):
    tile = icons.app_icon().pixmap(64, 64).toImage().pixelColor(32, 6)  # above the mark
    assert theme.ACCENT["dark"].lower() == tile.name()


@pytest.mark.parametrize("mode", ["dark", "light", "system"])
def test_stylesheet_names_one_font_family(mode):
    families = re.findall(r"font-family:\s*([^;]+);", theme.build_stylesheet(mode))
    assert families, "the stylesheet sets the font"
    assert all("," not in f for f in families), families  # a fallback list costs ~0.8 s at startup


def test_no_inline_stylesheets_left_in_the_ui():
    # theme.py sets the one application-wide stylesheet; nothing else may style inline.
    offenders = [
        p.name for p in UI.glob("*.py") if p.name != "theme.py" and ".setStyleSheet(" in p.read_text(encoding="utf-8")
    ]
    assert offenders == []


def test_system_theme_is_a_valid_preference(qapp, tmp_path):
    target = tmp_path / "settings.json"
    save_shared_theme("system", target)
    assert load_shared_theme(target) == "system"
    assert theme.apply_theme(qapp, "system") in ("dark", "light")
    assert theme.normalize_theme("neon") == "dark"


def test_every_nav_icon_renders(qapp):
    for name, lucide in icons.NAV_ICONS.items():
        assert not icons.icon_pixmap(lucide, "#ffffff").isNull(), lucide
        assert not icons.nav_icon(name, "#ffffff").isNull()


def test_settings_offers_system_and_the_window_follows_it(qapp, tmp_path):
    win = window(tmp_path)
    try:
        combo = win.settings_view.theme_combo
        assert [combo.itemData(i) for i in range(combo.count())] == ["dark", "light", "system"]
        win.apply_theme_mode("system")
        assert win.theme_mode == "system"
        win.follow_system_theme()  # the OS switched: restyles without error
        win._toggle_theme()        # from "system", toggling picks the opposite of what is shown
        assert win.theme_mode in ("dark", "light")
    finally:
        win.close()


def test_empty_workspace_shows_empty_states(qapp, tmp_path):
    win = window(tmp_path)
    try:
        assert not win.draft_view.empty_state.isHidden() and win.draft_view.draft_list.isHidden()
        assert win.draft_view.empty_state.title_label.text() == "No drafts yet"
        assert not win.schedule_view.empty_state.isHidden() and win.schedule_view.table.isHidden()
    finally:
        win.close()


def test_damaged_presets_file_shows_a_warning_banner(qapp, tmp_path):
    (tmp_path / "presets.json").write_text("{not json", encoding="utf-8")
    win = window(tmp_path)
    try:
        banner = win.brief_view.preset_banner
        assert not banner.isHidden() and banner.property("tone") == "warning"
        assert "damaged" in banner.label.text()
    finally:
        win.close()


def test_primary_actions_and_badges(qapp, tmp_path):
    win = window(tmp_path)
    try:
        for button in (win.brief_view.generate_btn, win.draft_view.approve_btn, win.schedule_view.schedule_btn):
            assert button.property("variant") == "primary", button.text()
        pill = win.draft_view.scorecard_widget.readiness_pill
        assert pill.property("badge") is True and pill.property("badgeTone") == "neutral"
        guide = win.open_guide()
        assert guide.next_btn.property("variant") == "primary" and guide.step_title.styleSheet() == ""
        guide.close()
    finally:
        win.close()


def test_narrow_window_stacks_columns(qapp, tmp_path):
    win = window(tmp_path)
    try:
        win.show()
        win.resize(900, 600)
        qapp.processEvents()
        assert win.draft_view.main_splitter.orientation() == Qt.Vertical
        win.resize(1280, 800)
        qapp.processEvents()
        assert win.draft_view.main_splitter.orientation() == Qt.Horizontal
    finally:
        win.close()


def test_start_theme_sets_the_bundled_font(qapp):
    from plumbnote_common.design import FONT_UI

    from plumbstudio.ui import app as app_module

    assert app_module.start_theme(qapp, "light") == "light"
    assert qapp.font().family() == FONT_UI
