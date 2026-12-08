"""Milestone G tests: Workspace Backup/Restore (.zip + SHA-256 manifest validation),
Global full-text Search & Tag filter bar, and Customizable Pre-Publish Review Checklist
+ offscreen Qt 6 GUI regression tests.
"""

from __future__ import annotations

import json
import os
import zipfile

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from plumbstudio.backup import (
    export_workspace_backup,
    restore_workspace_backup,
    validate_backup_archive,
)
from plumbstudio.checklist import ReviewChecklistStore
from plumbstudio.generator import generate_drafts
from plumbstudio.models import Brief
from plumbstudio.presets import PresetManager
from plumbstudio.queue import EditorialQueue
from plumbstudio.search import search_workspace
from plumbstudio.templates import list_starter_templates


@pytest.fixture(autouse=True)
def confirm_replace(monkeypatch):
    """Restore asks "Replace current workspace?"; a modal blocks forever offscreen, so answer Yes."""
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QMessageBox

    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))


def test_workspace_backup_restore_and_manifest_validation(tmp_path):
    src_dir = tmp_path / "src_ws"
    queue = EditorialQueue(str(src_dir / "workspace.json"))
    brief = Brief(
        product="Field Notes Kit",
        benefit="Capture site observations in one pocket notebook.",
        cta="Preview the field guide.",
        audience="Field teams",
    )
    queue.enqueue(generate_drafts(brief, channels=["Email", "Social"]))
    checklist = ReviewChecklistStore(src_dir)
    checklist.add_item("Verify regional pricing", required=True)

    backup_zip = tmp_path / "backup.zip"
    manifest = export_workspace_backup(src_dir, backup_zip)
    assert manifest["format_version"] == 1
    assert "workspace.json" in manifest["files"]
    assert "checklist.json" in manifest["files"]

    validated = validate_backup_archive(backup_zip)
    assert validated["files"] == manifest["files"]

    # Restore into a fresh directory
    dst_dir = tmp_path / "dst_ws"
    restored = restore_workspace_backup(backup_zip, dst_dir)
    assert "workspace.json" in restored
    assert "checklist.json" in restored
    restored_queue = EditorialQueue(str(dst_dir / "workspace.json"))
    assert len(restored_queue.list_drafts()) == 2

    # Tampered archive fails checksum validation
    tampered_zip = tmp_path / "tampered.zip"
    with zipfile.ZipFile(backup_zip, "r") as zin, zipfile.ZipFile(tampered_zip, "w") as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "workspace.json":
                data = data + b" "
            zout.writestr(item, data)
    with pytest.raises(ValueError, match="Checksum mismatch"):
        validate_backup_archive(tampered_zip)

    # Path traversal archive rejected
    evil_zip = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil_zip, "w") as zout:
        zout.writestr("../escape.txt", "nope")
        zout.writestr("manifest.json", json.dumps({"format_version": 1, "files": {}}))
    with pytest.raises(ValueError, match="Unsafe path"):
        validate_backup_archive(evil_zip)


def test_global_search_and_tag_filtering(tmp_path):
    queue = EditorialQueue(str(tmp_path / "workspace.json"))
    brief = Brief(
        product="Field Notes Kit",
        benefit="Capture site observations in one pocket notebook.",
        cta="Preview the field guide.",
        audience="Field teams",
    )
    drafts = generate_drafts(brief, channels=["Email", "Social"])
    queue.enqueue(drafts)
    queue.approve(drafts[0].draft_id, reviewer="lead")
    presets = PresetManager(tmp_path).list_presets()
    templates = list_starter_templates()

    all_hits = search_workspace("Field Notes", drafts=queue.list_drafts(), templates=templates, presets=presets)
    assert any(h.kind == "draft" for h in all_hits)
    assert any(h.kind == "template" for h in all_hits)

    approved_only = search_workspace("", drafts=queue.list_drafts(), templates=templates, presets=presets, tag="approved")
    assert len(approved_only) == 1
    assert approved_only[0].item_id == drafts[0].draft_id

    preset_hits = search_workspace("B2B", drafts=queue.list_drafts(), templates=templates, presets=presets, tag="preset")
    assert len(preset_hits) == 1
    assert preset_hits[0].kind == "preset"


def test_milestone_g_offscreen_gui_backup_search_and_checklist(tmp_path):
    pytest.importorskip("PySide6")
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from plumbstudio.ui.main_window import PlumbStudioMainWindow

    app = QApplication.instance() or QApplication([])
    ws_dir = tmp_path / "ws"
    window = PlumbStudioMainWindow(
        workspace_path=str(ws_dir / "workspace.json"),
        providers_path=tmp_path / "providers.json",
        settings_path=tmp_path / "settings.json",
        ui_state_path=tmp_path / "ui_state.ini",
    )

    # 1. Seed sample workspace & test GlobalSearchBar full-text + jump
    window.load_sample_workspace("saas-launch")
    window.search_bar.search_input.setText("PulseGrid")
    hits = window.search_bar.run_search()
    assert len(hits) >= 2
    assert window.search_bar.activate_hit(0) is True

    # Tag filter to templates -> jump to Brief & Brand
    window.search_bar.search_input.setText("Seasonal")
    window.search_bar.tag_combo.setCurrentIndex(
        window.search_bar.tag_combo.findData("template")
    )
    tpl_hits = window.search_bar.run_search()
    assert len(tpl_hits) == 1
    assert window.search_bar.activate_hit(0) is True
    assert window.stack.currentIndex() == 0
    assert window.brief_view.product_input.text() == "TrailBrew Thermal Flask"

    # 2. Pre-Publish Review Checklist widget: add custom item, check all required -> Ready
    window.nav_list.setCurrentRow(2)
    cl = window.schedule_view.checklist_widget
    custom_id = cl.add_custom_item("Confirm launch window", required=True)
    assert custom_id is not None
    assert not cl.store.is_ready()
    for row in range(cl.items_list.count()):
        cl.items_list.item(row).setCheckState(Qt.Checked)
    app.processEvents()
    assert cl.store.is_ready()
    assert "Ready" in cl.summary_label.text()

    # 3. Backup workspace (.zip) and restore into fresh workspace
    backup_zip = tmp_path / "gui_backup.zip"
    manifest = window.backup_workspace_to(backup_zip)
    assert "workspace.json" in manifest["files"]
    assert "checklist.json" in manifest["files"]

    # Switch to a fresh empty workspace and restore from zip
    fresh_ws = tmp_path / "fresh" / "workspace.json"
    window.set_workspace_path(fresh_ws)
    assert len(window.queue.list_drafts()) == 0
    restored = window.restore_workspace_from(backup_zip)
    assert "workspace.json" in restored
    assert len(window.queue.list_drafts()) == 3
    assert window.schedule_view.checklist_widget.store.is_ready()

    window.close()


def test_backup_round_trip_for_custom_named_workspace(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "campaign.json").write_text('{"drafts": []}\n', encoding="utf-8")
    (src / "campaign.schedules.json").write_text('{"schedules": []}\n', encoding="utf-8")
    zip_path = tmp_path / "b.zip"
    manifest = export_workspace_backup(
        src,
        zip_path,
        file_map={
            "workspace.json": src / "campaign.json",
            "schedules.json": src / "campaign.schedules.json",
        },
    )
    assert set(manifest["files"]) >= {"workspace.json", "schedules.json"}

    dst = tmp_path / "dst"
    restored = restore_workspace_backup(
        zip_path, dst, file_map={"workspace.json": dst / "other.json"}
    )
    assert "workspace.json" in restored
    assert (dst / "other.json").read_text(encoding="utf-8") == '{"drafts": []}\n'
    assert not list(dst.glob("*.restore-tmp"))


def test_corrupt_checklist_falls_back_to_defaults(tmp_path):
    from plumbstudio.checklist import ReviewChecklistStore

    (tmp_path / "checklist.json").write_text("{not json", encoding="utf-8")
    store = ReviewChecklistStore(tmp_path)
    assert len(store.items) >= 3
    assert not store.is_ready()


def test_gui_backup_includes_brief_store_for_custom_workspace(tmp_path):
    pytest.importorskip("PySide6")
    import zipfile

    from PySide6.QtWidgets import QApplication

    from plumbstudio.ui.main_window import PlumbStudioMainWindow

    app = QApplication.instance() or QApplication([])
    window = PlumbStudioMainWindow(
        workspace_path=str(tmp_path / "campaign.json"),
        providers_path=tmp_path / "providers.json",
        settings_path=tmp_path / "settings.json",
        ui_state_path=tmp_path / "ui_state.ini",
    )
    window.load_sample_workspace("field-notes-demo")
    manifest = window.backup_workspace_to(tmp_path / "b.zip")
    assert {"workspace.json", "schedules.json", "briefs.json"} <= set(manifest["files"])
    with zipfile.ZipFile(tmp_path / "b.zip") as zf:
        assert "briefs.json" in zf.namelist()
    window.close()


def _review_window(tmp_path):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from plumbstudio.ui.main_window import PlumbStudioMainWindow

    QApplication.instance() or QApplication([])
    window = PlumbStudioMainWindow(
        workspace_path=str(tmp_path / "workspace.json"),
        providers_path=tmp_path / "providers.json",
        settings_path=tmp_path / "settings.json",
        ui_state_path=tmp_path / "ui_state.ini",
    )
    window.load_sample_workspace("field-notes-demo")
    return window


def _zip_with(tmp_path, files):
    import hashlib

    path = tmp_path / "crafted.zip"
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
        zf.writestr(
            "manifest.json",
            json.dumps(
                {
                    "format_version": 1,
                    "files": {n: hashlib.sha256(d).hexdigest() for n, d in files.items()},
                }
            ),
        )
    return path


def test_restore_of_unusable_workspace_rolls_back(tmp_path):
    window = _review_window(tmp_path)
    before = (tmp_path / "workspace.json").read_bytes()
    bad = _zip_with(tmp_path, {"workspace.json": b'{"hello": 1}'})
    with pytest.raises(ValueError):
        window.restore_workspace_from(bad)
    assert (tmp_path / "workspace.json").read_bytes() == before
    assert (tmp_path / "schedules.json").exists()
    assert len(window.queue.list_drafts()) == len(window.draft_view._queue.list_drafts()) > 0
    window.close()


def test_restore_asks_before_discarding_unsaved_edits(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    window = _review_window(tmp_path)
    draft = window.queue.list_drafts()[0]
    window.draft_view.select_draft(draft.draft_id)
    window.backup_workspace_to(tmp_path / "b.zip")
    asked = []
    monkeypatch.setattr(
        QMessageBox, "question", staticmethod(lambda *a, **k: asked.append(1) or QMessageBox.No)
    )
    window.draft_view.body_input.setPlainText("UNSAVED EDIT")
    assert window.restore_workspace_from(tmp_path / "b.zip") is None
    assert asked
    assert window.draft_view.body_input.toPlainText() == "UNSAVED EDIT"
    window.draft_view._load_draft(window.queue.get_draft(draft.draft_id))
    window.close()


def test_switching_workspace_clears_undo_history(tmp_path):
    window = _review_window(tmp_path)
    window.backup_workspace_to(tmp_path / "b.zip")
    window.draft_view.draft_list.selectAll()
    assert window.draft_view.bulk_approve(reviewer="qa") > 0
    assert window.undo_stack.canUndo()
    window.restore_workspace_from(tmp_path / "b.zip")
    restored = (tmp_path / "workspace.json").read_bytes()
    assert not window.undo_stack.canUndo()
    window.undo()
    window.redo()
    assert (tmp_path / "workspace.json").read_bytes() == restored
    window.close()


def test_restore_returns_workspace_to_backup_state(tmp_path):
    src = tmp_path / "ws"
    src.mkdir()
    (src / "workspace.json").write_text('{"drafts": {}}', encoding="utf-8")
    export_workspace_backup(src, tmp_path / "b.zip")
    (src / "schedules.json").write_text('{"schedules": []}', encoding="utf-8")
    restore_workspace_backup(tmp_path / "b.zip", src)
    assert not (src / "schedules.json").exists()


def test_damaged_or_malformed_archives_raise_value_error(tmp_path):
    good = _zip_with(tmp_path, {"workspace.json": b'{"drafts": {}}' * 50})
    raw = bytearray(good.read_bytes())
    start = raw.find(b'{"drafts"')
    raw[start + 5] ^= 0xFF  # corrupt the stored member -> CRC error on read
    damaged = tmp_path / "damaged.zip"
    damaged.write_bytes(bytes(raw))
    with pytest.raises(ValueError):
        validate_backup_archive(damaged)

    bad_hash = tmp_path / "bad_hash.zip"
    with zipfile.ZipFile(bad_hash, "w") as zf:
        zf.writestr("workspace.json", "{}")
        zf.writestr("manifest.json", json.dumps({"format_version": 1, "files": {"workspace.json": 123}}))
    with pytest.raises(ValueError):
        validate_backup_archive(bad_hash)


def test_search_hit_reaches_draft_hidden_by_filters(tmp_path):
    window = _review_window(tmp_path)
    dv = window.draft_view
    drafts = window.queue.list_drafts()
    hidden = next(d for d in drafts if d.status == "awaiting_review")
    shown = next(d for d in drafts if d.status != "awaiting_review")
    dv.select_draft(shown.draft_id)
    dv.status_filter.setCurrentIndex(dv.status_filter.findData(shown.status))
    window._on_search_hit("draft", hidden.draft_id)
    assert dv._current_draft_id == hidden.draft_id
    window.close()
