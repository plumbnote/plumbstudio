"""Milestone D tests: reschedule controls, .ics calendar export, reusable Brand Voice &
Channel Preset Manager (JSON import/export), diff word-count/readability stats, and
full offscreen Qt 6 GUI regression tests.
"""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from plumbstudio.generator import generate_drafts
from plumbstudio.models import BrandGuidelines, Brief
from plumbstudio.presets import BrandPreset, PresetManager
from plumbstudio.queue import EditorialQueue
from plumbstudio.readability import analyze_text
from plumbstudio.scheduler import LocalSchedulingAdapter


def test_reschedule_and_ics_export_core(tmp_path):
    brief = Brief(
        product="Field Notes Kit",
        benefit="Capture site observations in one pocket notebook.",
        cta="Preview the field guide.",
        audience="Field teams",
    )
    draft = generate_drafts(brief, channels=["Email"])[0]
    queue = EditorialQueue(str(tmp_path / "workspace.json"))
    queue.enqueue([draft])
    queue.approve(draft.draft_id, reviewer="lead")

    scheduler = LocalSchedulingAdapter(str(tmp_path / "schedules.json"))
    rec = scheduler.schedule(draft, "2099-12-01T10:00:00Z")

    updated = scheduler.reschedule(rec.schedule_id, "2099-12-05T15:30:00Z", drafts=queue.drafts)
    assert updated.scheduled_for == "2099-12-05T15:30:00Z"
    assert updated.status == "scheduled"

    ics_path = tmp_path / "campaign.ics"
    scheduler.export_ics(ics_path)
    ics_text = ics_path.read_text(encoding="utf-8")
    assert "BEGIN:VCALENDAR" in ics_text
    assert "BEGIN:VEVENT" in ics_text
    assert "DTSTART:20991205T153000Z" in ics_text
    assert "END:VCALENDAR" in ics_text
    assert f"UID:{rec.schedule_id}@plumbstudio.plumbnote.com" in ics_text

    # Delivered schedule cannot be rescheduled
    scheduler.mark_delivered(rec.schedule_id, drafts=queue.drafts)
    with pytest.raises(ValueError, match="already delivered"):
        scheduler.reschedule(rec.schedule_id, "2099-12-06T10:00:00Z", drafts=queue.drafts)


def test_preset_manager_crud_and_json_import_export(tmp_path):
    mgr = PresetManager(tmp_path / "ws1")
    defaults = mgr.list_presets()
    assert len(defaults) >= 3

    custom = BrandPreset(
        preset_id="custom-dev",
        name="Developer Docs Tone",
        description="Crisp technical tone",
        brand=BrandGuidelines(
            voice="Technical and concise",
            banned_terms=["synergy"],
            channel_max_lengths={"Email": 1500, "Social": 240},
        ),
        channels=["Email", "Blog"],
    )
    mgr.save_preset(custom)

    exported = tmp_path / "presets_export.json"
    mgr.export_json(exported)
    assert exported.exists()

    mgr2 = PresetManager(tmp_path / "ws2")
    imported_count = mgr2.import_json(exported)
    assert imported_count >= 4
    reloaded = mgr2.get_preset("custom-dev")
    assert reloaded is not None
    assert reloaded.brand.voice == "Technical and concise"
    assert reloaded.channels == ["Email", "Blog"]
    assert mgr2.delete_preset("custom-dev") is True
    assert mgr2.get_preset("custom-dev") is None


def test_readability_and_word_count_delta():
    v1 = "Meet Field Notes Kit. Capture site notes fast."
    v2 = "Meet Field Notes Kit. Capture site observations in one waterproof pocket notebook every single day."
    stats = analyze_text(v2, prior_text=v1)
    assert stats.words == 15
    assert stats.word_delta == 7
    assert stats.sentences == 2
    assert 0.0 <= stats.flesch_score <= 100.0
    summary = stats.summary(prior_version=1)
    assert "15 words (+7 vs v1)" in summary
    assert "Readability" in summary

    empty = analyze_text("")
    assert empty.words == 0
    assert empty.reading_seconds == 0


def test_milestone_d_end_to_end_offscreen_gui(tmp_path):
    pytest.importorskip("PySide6")
    from PySide6.QtCore import QDate, QDateTime, Qt, QTime, QTimeZone
    from PySide6.QtWidgets import QApplication

    from plumbstudio.ui.main_window import PlumbStudioMainWindow

    app = QApplication.instance() or QApplication([])
    window = PlumbStudioMainWindow(
        workspace_path=str(tmp_path / "workspace.json"),
        providers_path=tmp_path / "providers.json",
        settings_path=tmp_path / "settings.json",
        ui_state_path=tmp_path / "ui_state.ini",
    )

    # 1. Apply reusable preset in BriefWorkspaceWidget + test Undo/Redo
    assert window.brief_view.apply_preset("preset-b2b") is True
    assert window.brief_view.voice_input.text() == "Confident, crisp, and analytical"
    assert set(window.brief_view.selected_channels()) == {"Email", "LinkedIn", "Blog"}

    # Save custom preset & export/import JSON roundtrip
    window.brief_view.voice_input.setText("Direct Engineering Voice")
    saved = window.brief_view.save_current_as_preset("Engineering Voice")
    presets_json = tmp_path / "shared_presets.json"
    window.brief_view.export_presets_to(presets_json)
    assert window.brief_view.import_presets_from(presets_json) >= 4
    assert window.brief_view.preset_combo.findData(saved.preset_id) >= 0

    # 2. Load sample workspace, revise a draft, and verify live readability & word-count delta
    window.load_sample_workspace("field-notes-demo")
    draft = window.queue.list_drafts()[0]
    window.draft_view.select_draft(draft.draft_id)
    assert "words" in window.draft_view.stats_label.text()

    window.draft_view.body_input.setPlainText(
        window.draft_view.body_input.toPlainText()
        + " Built for rugged daily site inspections."
    )
    window.draft_view.author_input.setText("copywriter")
    window.draft_view.note_input.setText("Added durability detail")
    window.draft_view._save_revision()
    app.processEvents()
    stats_text = window.draft_view.stats_label.text()
    assert "vs v1" in stats_text
    assert "Readability" in stats_text

    # 3. Approve, schedule, reschedule in ScheduleBoardWidget, and export .ics
    window.draft_view._approve()
    window.nav_list.setCurrentRow(2)
    window.schedule_view.refresh()

    sched_id = window.schedule_view.schedule_draft_id(
        draft.draft_id, "2099-12-10T09:00:00Z"
    )
    # Select the new schedule row in the table
    for row in range(window.schedule_view.table.rowCount()):
        if window.schedule_view.table.item(row, 0).data(Qt.UserRole) == sched_id:
            window.schedule_view.table.selectRow(row)
            window.schedule_view.table.setCurrentCell(row, 0)
            break

    new_dt = QDateTime(QDate(2099, 12, 15), QTime(14, 30), QTimeZone(b"UTC"))
    window.schedule_view.schedule_datetime.setDateTime(new_dt)
    rescheduled_id = window.schedule_view.reschedule_selected()
    assert rescheduled_id == sched_id
    assert window.scheduler.schedules[sched_id].scheduled_for == "2099-12-15T14:30:00Z"

    ics_out = tmp_path / "board_export.ics"
    window.schedule_view.export_ics(ics_out)
    ics_content = ics_out.read_text(encoding="utf-8")
    assert "BEGIN:VCALENDAR" in ics_content
    assert "DTSTART:20991215T143000Z" in ics_content

    window.close()
