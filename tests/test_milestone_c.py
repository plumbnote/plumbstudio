"""Comprehensive offscreen Qt 6 GUI regression tests for Milestone C:
- Starter brief templates & interactive sample workspace seeding
- Empty-state quick actions in DraftComposerWidget
- Undo/Redo stack (Ctrl+Z / Ctrl+Y) for both Brief and Draft edits
- End-to-end GUI regression covering Command Palette (Ctrl+K), live provider/theme
  reload, undo/redo, and Markdown/HTML campaign export.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from plumbstudio.settings_sync import load_shared_theme, save_shared_theme
from plumbstudio.templates import (
    get_starter_template,
    list_starter_templates,
    populate_sample_workspace,
)


def test_starter_templates_catalog_and_sample_workspace_seeder(tmp_path):
    from plumbstudio.queue import EditorialQueue
    from plumbstudio.scheduler import LocalSchedulingAdapter

    templates = list_starter_templates()
    assert len(templates) >= 3
    ids = {t["id"] for t in templates}
    assert {"field-notes-demo", "saas-launch", "seasonal-campaign"}.issubset(ids)
    assert get_starter_template("saas-launch")["brief"]["product"] == "PulseGrid Analytics"
    assert get_starter_template("nonexistent") is None

    queue = EditorialQueue(str(tmp_path / "workspace.json"))
    scheduler = LocalSchedulingAdapter(str(tmp_path / "schedules.json"))
    brief, draft_count, sched_count = populate_sample_workspace(
        queue, scheduler, template_id="saas-launch"
    )
    assert brief.product == "PulseGrid Analytics"
    assert draft_count == 3
    assert sched_count == 1
    assert len(queue.list_drafts()) == 3
    assert len(scheduler.list_schedules(status="scheduled")) == 1


def test_empty_state_quick_actions_and_sample_workspace_ui(tmp_path):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from plumbstudio.ui.main_window import PlumbStudioMainWindow

    app = QApplication.instance() or QApplication([])
    window = PlumbStudioMainWindow(
        workspace_path=str(tmp_path / "workspace.json"),
        providers_path=tmp_path / "providers.json",
        settings_path=tmp_path / "settings.json",
        ui_state_path=tmp_path / "ui_state.ini",
    )

    # Queue starts empty -> empty-state quick actions panel is visible
    window.nav_list.setCurrentRow(1)
    assert not window.draft_view.empty_state_panel.isHidden()

    # Clicking "Go to Brief & Brand" navigates to page 0
    window.draft_view.empty_new_brief_btn.click()
    assert window.stack.currentIndex() == 0

    # Clicking "Load Sample Workspace" from empty state populates queue & hides empty panel
    window.nav_list.setCurrentRow(1)
    window.draft_view.empty_load_sample_btn.click()
    app.processEvents()

    assert len(window.queue.list_drafts()) == 3
    assert len(window.scheduler.list_schedules()) == 1
    assert window.draft_view.empty_state_panel.isHidden()
    assert window.stack.currentIndex() == 1
    window.close()


def test_undo_redo_for_brief_and_draft_edits(tmp_path):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from plumbstudio.ui.main_window import PlumbStudioMainWindow

    app = QApplication.instance() or QApplication([])
    window = PlumbStudioMainWindow(
        workspace_path=str(tmp_path / "workspace.json"),
        providers_path=tmp_path / "providers.json",
        settings_path=tmp_path / "settings.json",
        ui_state_path=tmp_path / "ui_state.ini",
    )

    # 1. Brief undo/redo via starter template load
    window.brief_view.product_input.setText("Original Product")
    assert window.brief_view.apply_starter_template("saas-launch") is True
    assert window.brief_view.product_input.text() == "PulseGrid Analytics"

    # Undo restores "Original Product"
    assert window.undo() is True
    assert window.brief_view.product_input.text() == "Original Product"

    # Redo reapplies "PulseGrid Analytics"
    assert window.redo() is True
    assert window.brief_view.product_input.text() == "PulseGrid Analytics"

    # 2. Draft editor undo/redo
    window.load_sample_workspace("field-notes-demo")
    first_draft = window.queue.list_drafts()[0]
    window.draft_view.select_draft(first_draft.draft_id)
    original_body = window.draft_view.body_input.toPlainText()

    before = window.draft_view.snapshot_editor_state()
    window.draft_view.body_input.setPlainText(original_body + "\nExtra launch note.")
    assert window.draft_view.record_draft_edit(before, "Append launch note") is True
    assert "Extra launch note." in window.draft_view.body_input.toPlainText()

    # Undo via MainWindow.undo() (Ctrl+Z)
    assert window.undo() is True
    assert window.draft_view.body_input.toPlainText() == original_body

    # Redo via MainWindow.redo() (Ctrl+Y)
    assert window.redo() is True
    assert "Extra launch note." in window.draft_view.body_input.toPlainText()

    # Reset dirty state before closing cleanly
    window.undo()
    app.processEvents()
    window.close()


def test_full_regression_palette_live_reload_undo_and_export(tmp_path):
    pytest.importorskip("PySide6")
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtWidgets import QApplication

    from plumbstudio.ui.main_window import PlumbStudioMainWindow

    app = QApplication.instance() or QApplication([])
    providers_file = tmp_path / "providers.json"
    settings_file = tmp_path / "settings.json"
    ui_state_file = tmp_path / "ui_state.ini"
    workspace = tmp_path / "workspace.json"

    save_shared_theme("dark", settings_file)
    window = PlumbStudioMainWindow(
        workspace_path=str(workspace),
        providers_path=providers_file,
        settings_path=settings_file,
        ui_state_path=ui_state_file,
    )

    # Command Palette keyboard navigation + executing Load Sample Workspace
    palette = window.create_command_palette()
    assert palette.filter_commands("Sample Workspace") == 1
    assert palette.run_selected() is True
    assert len(window.queue.list_drafts()) == 3

    # Command Palette arrow-key navigation across multiple matches
    palette_nav = window.create_command_palette()
    assert palette_nav.filter_commands("Go to") == 4
    palette_nav.keyPressEvent(QKeyEvent(QKeyEvent.KeyPress, Qt.Key_Down, Qt.NoModifier))
    assert palette_nav.command_list.currentRow() == 1
    palette_nav.keyPressEvent(QKeyEvent(QKeyEvent.KeyPress, Qt.Key_Up, Qt.NoModifier))
    assert palette_nav.command_list.currentRow() == 0
    palette_nav.close()

    # Live reload of providers.json + settings.json theme switch
    providers_file.write_text(
        json.dumps(
            {
                "version": 1,
                "defaults": {"plumbstudio": "groq-free"},
                "providers": {
                    "groq-free": {
                        "type": "groq",
                        "name": "Groq Free",
                        "default_model": "llama-3.3-70b-versatile",
                        "enabled": True,
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    save_shared_theme("light", settings_file)
    window.settings_view._on_watched_change(str(providers_file))
    window.settings_view._on_watched_change(str(settings_file))
    app.processEvents()

    assert window.theme_mode == "light"
    assert load_shared_theme(settings_file) == "light"
    assert window.settings_view.providers_table.rowCount() == 1
    assert window.brief_view.provider_combo.findData("groq-free") >= 0

    # Campaign Markdown & HTML export regression
    md_path = window.export_campaign_markdown_to(tmp_path / "campaign.md")
    html_path = window.export_campaign_html_to(tmp_path / "campaign.html")
    md_text = md_path.read_text(encoding="utf-8")
    html_text = html_path.read_text(encoding="utf-8")
    assert "Field Notes Kit" in md_text
    assert "## Delivery Schedule" in md_text
    assert "<!DOCTYPE html>" in html_text
    assert "Field Notes Kit" in html_text
    assert "Delivery Schedule" in html_text

    window.close()
