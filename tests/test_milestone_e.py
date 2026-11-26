"""Milestone E tests: Campaign Readiness Scorecard & Channel Coverage widget,
multi-select bulk approve/reschedule/export with Undo/Redo support, and
--open-campaign / --import-brief CLI launch bridge + offscreen Qt regression tests.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from plumbstudio.generator import generate_drafts
from plumbstudio.models import BrandGuidelines, Brief
from plumbstudio.queue import EditorialQueue
from plumbstudio.scheduler import LocalSchedulingAdapter
from plumbstudio.scorecard import compute_campaign_scorecard


def test_campaign_scorecard_computation(tmp_path):
    empty = compute_campaign_scorecard([])
    assert empty.readiness_score == 0
    assert empty.readiness_label == "Empty"
    assert len(empty.missing_channels) == 4

    brief = Brief(
        product="Field Notes Kit",
        benefit="Capture site observations in one pocket notebook.",
        cta="Preview the field guide.",
        audience="Field teams",
        brand=BrandGuidelines(banned_terms=["forbidden"]),
    )
    drafts = generate_drafts(brief, channels=["Email", "Social", "LinkedIn", "Blog"])
    queue = EditorialQueue(str(tmp_path / "workspace.json"))
    queue.enqueue(drafts)

    sc_initial = compute_campaign_scorecard(queue.list_drafts())
    assert sc_initial.total_drafts == 4
    assert sc_initial.channel_coverage_pct == 100.0
    assert sc_initial.readiness_label == "In Review"

    for d in drafts:
        queue.approve(d.draft_id, reviewer="lead")
    sc_ready = compute_campaign_scorecard(queue.list_drafts())
    assert sc_ready.approved_count == 4
    assert sc_ready.readiness_score == 100
    assert sc_ready.readiness_label == "Ready to Ship"


def test_bulk_approve_reschedule_export_with_undo_and_scorecard_ui(tmp_path):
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

    # Generate 3 drafts via BriefWorkspaceWidget
    window.brief_view.apply_starter_template("saas-launch")
    window.brief_view._on_generate()
    app.processEvents()

    drafts = window.queue.list_drafts()
    assert len(drafts) >= 2
    assert window.draft_view.scorecard_widget.scorecard.total_drafts == len(drafts)
    assert "Channel coverage" in window.draft_view.scorecard_widget.coverage_label.text()

    # Multi-select all drafts in the queue list
    window.nav_list.setCurrentRow(1)
    window.draft_view.draft_list.selectAll()
    selected = window.draft_view.selected_draft_ids()
    assert len(selected) == len(drafts)

    # Bulk approve all selected drafts -> verify status & scorecard jump
    approved_count = window.draft_view.bulk_approve(reviewer="qa-lead")
    assert approved_count == len(drafts)
    assert all(d.status == "approved" for d in window.queue.list_drafts())
    assert window.draft_view.scorecard_widget.scorecard.approved_count == len(drafts)

    # Undo (Ctrl+Z) reverts bulk approval cleanly
    assert window.undo() is True
    assert all(d.status == "awaiting_review" for d in window.queue.list_drafts())

    # Redo (Ctrl+Y) reapplies bulk approval
    assert window.redo() is True
    assert all(d.status == "approved" for d in window.queue.list_drafts())

    # Bulk schedule/reschedule selected approved drafts -> verify schedules created + undoable
    sched_count = window.draft_view.bulk_reschedule(when="2026-12-20T12:00:00Z")
    assert sched_count == len(drafts)
    assert len(window.scheduler.list_schedules(status="scheduled")) == len(drafts)

    # Undo reverts bulk scheduling
    assert window.undo() is True
    assert len(window.scheduler.list_schedules(status="scheduled")) == 0

    # Redo reapplies bulk scheduling
    assert window.redo() is True
    assert len(window.scheduler.list_schedules(status="scheduled")) == len(drafts)

    # Bulk export only selected drafts to Markdown
    first_id = drafts[0].draft_id
    out_md = window.draft_view.bulk_export_markdown(
        tmp_path / "bulk_selected.md", draft_ids=[first_id]
    )
    content = out_md.read_text(encoding="utf-8")
    assert first_id in content
    assert "**Drafts:** 1" in content

    window.close()


def test_cli_bridge_open_campaign_and_import_brief(tmp_path):
    pytest.importorskip("PySide6")
    from plumbstudio.ui.app import main as gui_main, resolve_workspace

    campaign_dir = tmp_path / "q4-campaign"
    resolved = resolve_workspace(open_campaign=str(campaign_dir))
    assert resolved == campaign_dir / "workspace.json"

    # Smoke test launching GUI with --open-campaign and --import-brief
    exit_code = gui_main(
        [
            "--smoke-test",
            "--open-campaign",
            str(campaign_dir),
            "--import-brief",
            "demo/fixture.json",
        ]
    )
    assert exit_code == 0

    # Also test PlumbStudioMainWindow.import_brief_on_launch directly
    from plumbstudio.ui.main_window import PlumbStudioMainWindow

    win = PlumbStudioMainWindow(
        workspace_path=str(resolved),
        providers_path=tmp_path / "providers.json",
        settings_path=tmp_path / "settings.json",
        ui_state_path=tmp_path / "ui_state.ini",
    )
    win.import_brief_on_launch("demo/fixture.json")
    assert win.brief_view.product_input.text() == "Field Notes Kit"
    assert win.stack.currentIndex() == 0
    win.close()
