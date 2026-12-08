"""Tests for Milestone B: live provider/theme sync, Command Palette, persistent geometry,
campaign Markdown/HTML export, release workflow, and community health files.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from plumbstudio.exporter import (
    export_campaign_html,
    export_campaign_markdown,
    write_campaign_html,
    write_campaign_markdown,
)
from plumbstudio.generator import generate_drafts
from plumbstudio.models import Brief
from plumbstudio.queue import EditorialQueue
from plumbstudio.scheduler import LocalSchedulingAdapter
from plumbstudio.settings_sync import (
    load_shared_settings,
    load_shared_theme,
    save_shared_theme,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_shared_settings_theme_preserves_other_keys(tmp_path):
    settings_file = tmp_path / "settings.json"
    settings_file.write_text(
        json.dumps({"theme": "dark", "plumbcenter_version": "1.2.0", "telemetry": False}),
        encoding="utf-8",
    )
    assert load_shared_theme(settings_file) == "dark"

    save_shared_theme("light", settings_file)
    assert load_shared_theme(settings_file) == "light"
    raw = load_shared_settings(settings_file)
    assert raw["plumbcenter_version"] == "1.2.0"
    assert raw["telemetry"] is False

    with pytest.raises(ValueError):
        save_shared_theme("neon", settings_file)


def test_campaign_markdown_and_html_export(tmp_path):
    brief = Brief(
        product="Field Notes <Kit>",
        benefit="Capture site observations in one pocket notebook.",
        cta="Preview the field guide.",
        audience="Field teams",
    )
    drafts = generate_drafts(brief, channels=["Email", "Social"])
    queue = EditorialQueue(str(tmp_path / "workspace.json"))
    queue.enqueue(drafts)
    queue.approve(drafts[0].draft_id, reviewer="editor")

    scheduler = LocalSchedulingAdapter(str(tmp_path / "schedules.json"))
    rec = scheduler.schedule(drafts[0], "2099-12-01T10:00:00Z")
    scheduler.mark_delivered(rec.schedule_id, drafts=queue.drafts, receipt="ok-1")

    md = export_campaign_markdown(queue.list_drafts(), schedules=scheduler.list_schedules())
    assert "# PlumbStudio Campaign Export" in md
    assert "## Channel Drafts" in md
    assert "## Schedule" in md
    assert rec.schedule_id in md
    # Raw HTML from a brief must not become live markup in a rendered Markdown export
    assert "Field Notes &lt;Kit>" in md and "<Kit>" not in md

    html_doc = export_campaign_html(queue.list_drafts(), schedules=scheduler.list_schedules())
    assert "<!DOCTYPE html>" in html_doc
    # Ensure HTML special characters are escaped
    assert "Field Notes &lt;Kit&gt;" in html_doc
    assert rec.schedule_id in html_doc

    md_path = write_campaign_markdown(tmp_path / "campaign.md", queue.list_drafts(), scheduler.list_schedules())
    html_path = write_campaign_html(tmp_path / "campaign.html", queue.list_drafts(), scheduler.list_schedules())
    assert md_path.exists() and html_path.exists()


def test_release_workflow_and_community_files_present():
    release_yml = REPO_ROOT / ".github" / "workflows" / "release.yml"
    contributing = REPO_ROOT / "CONTRIBUTING.md"
    security = REPO_ROOT / "SECURITY.md"

    assert release_yml.exists()
    content = release_yml.read_text(encoding="utf-8")
    assert "v*" in content
    assert "packaging\\build.ps1" in content
    assert "action-gh-release" in content

    assert contributing.exists()
    assert "QT_QPA_PLATFORM=offscreen" in contributing.read_text(encoding="utf-8")

    assert security.exists()
    assert "providers.json" in security.read_text(encoding="utf-8")


def test_live_provider_and_theme_sync_command_palette_and_geometry(tmp_path):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from plumbstudio.ui.main_window import PlumbStudioMainWindow

    app = QApplication.instance() or QApplication([])

    providers_file = tmp_path / "providers.json"
    settings_file = tmp_path / "settings.json"
    ui_state_file = tmp_path / "ui_state.ini"
    workspace = tmp_path / "workspace.json"

    # Pre-seed shared theme = light
    save_shared_theme("light", settings_file)

    window = PlumbStudioMainWindow(
        workspace_path=str(workspace),
        providers_path=providers_file,
        settings_path=settings_file,
        ui_state_path=ui_state_file,
    )
    assert window.theme_mode == "light"

    # Simulate PlumbCenter updating providers.json and settings.json externally
    providers_file.write_text(
        json.dumps(
            {
                "version": 1,
                "defaults": {"plumbstudio": "local-ollama"},
                "providers": {
                    "local-ollama": {
                        "type": "ollama",
                        "name": "Local Ollama",
                        "default_model": "llama3.2",
                        "enabled": True,
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    save_shared_theme("dark", settings_file)
    window.settings_view._on_watched_change(str(providers_file))
    window.settings_view._on_watched_change(str(settings_file))
    app.processEvents()

    assert window.settings_view.providers_table.rowCount() == 1
    assert window.brief_view.provider_combo.findData("local-ollama") >= 0
    assert window.theme_mode == "dark"

    # Command Palette filtering & execution
    palette = window.create_command_palette()
    assert palette.filter_commands("Schedule") >= 1
    assert palette.run_selected() is True
    assert window.stack.currentIndex() == 2

    palette2 = window.create_command_palette()
    assert palette2.filter_commands("Toggle Dark / Light") == 1
    assert palette2.run_selected() is True
    assert window.theme_mode == "light"
    assert load_shared_theme(settings_file) == "light"

    # Export campaign Markdown & HTML from MainWindow
    md_out = window.export_campaign_markdown_to(tmp_path / "out.md")
    html_out = window.export_campaign_html_to(tmp_path / "out.html")
    assert md_out.exists() and html_out.exists()

    # Persistent window & splitter geometry (within 800x600 offscreen virtual screen)
    window.resize(720, 520)
    window.draft_view.main_splitter.setSizes([200, 320, 200])
    window.save_ui_state()
    assert ui_state_file.exists()

    window2 = PlumbStudioMainWindow(
        workspace_path=str(workspace),
        providers_path=providers_file,
        settings_path=settings_file,
        ui_state_path=ui_state_file,
    )
    assert window2.width() == 720
    assert window2.height() == 520
    window.close()
    window2.close()
