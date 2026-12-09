"""Regression tests for the independent review of the MVP hardening branch."""

from __future__ import annotations

import json
import os
import zipfile

import pytest

from plumbstudio import _io
from plumbstudio.backup import export_workspace_backup, restore_workspace_backup
from plumbstudio.cli import main as cli_main
from plumbstudio.generator import find_unsupported_claims, generate_drafts
from plumbstudio.models import Brief, ScheduleRecord
from plumbstudio.presets import PresetManager
from plumbstudio.queue import EditorialQueue
from plumbstudio.scheduler import LocalSchedulingAdapter, csv_safe, format_schedules_ics

from test_mvp_hardening import BRIEF, _brief_file, _cli, window  # noqa: F401  (window is a fixture)

FUTURE = "2099-01-11T09:00:00Z"


def _queue_with_failing_draft(tmp_path):
    queue = EditorialQueue(str(tmp_path / "workspace.json"))
    brief = Brief.from_dict(dict(BRIEF))
    draft = generate_drafts(brief, ["Email"])[0]
    queue.enqueue([draft])
    queue.revise(draft.draft_id, "Award-winning and 99% better.", "me", brief=brief)
    return queue, draft


# -- 1. approval gate ---------------------------------------------------------


def test_approve_refuses_failed_checks_unless_overridden_and_records_the_override(tmp_path):
    queue, draft = _queue_with_failing_draft(tmp_path)
    with pytest.raises(ValueError, match="unsupported_claims"):
        queue.approve(draft.draft_id, "lead")
    assert queue.get_draft(draft.draft_id).status != "approved"
    queue.approve(draft.draft_id, "lead", "ship it", allow_failed=True)
    approved = queue.get_draft(draft.draft_id)
    assert approved.status == "approved"
    note = approved.review_notes[-1].note
    assert "failed checks" in note and "unsupported_claims" in note and "ship it" in note


def test_cli_approve_needs_force_for_failed_checks(tmp_path, capsys):
    assert _cli(tmp_path, "generate", _brief_file(tmp_path), "--channels", "Email") == 0
    draft_id = EditorialQueue(str(tmp_path / "workspace.json")).list_drafts()[0].draft_id
    assert _cli(tmp_path, "revise", draft_id, "--body", "Award-winning and 99% better.", "--author", "me") == 0
    assert _cli(tmp_path, "approve", draft_id, "--reviewer", "lead") == 1  # refused by a rule
    assert "--force" in capsys.readouterr().err
    assert _cli(tmp_path, "schedule", draft_id, "--at", FUTURE) != 0  # still not approved
    assert _cli(tmp_path, "approve", draft_id, "--reviewer", "lead", "--force") == 0
    assert _cli(tmp_path, "inspect", draft_id) == 0
    assert "failed checks" in capsys.readouterr().out


def test_gui_approve_anyway_is_recorded(window):
    from PySide6.QtWidgets import QMessageBox

    window.load_sample_workspace()
    draft = next(d for d in window.queue.list_drafts() if d.status == "awaiting_review")
    window.queue.revise(draft.draft_id, "Award-winning and 99% better.", "me")
    window.draft_view.refresh_queue_list()
    window.draft_view.select_draft(draft.draft_id)
    window.answers["question"] = QMessageBox.Yes
    window.draft_view.approve_btn.click()
    approved = window.queue.get_draft(draft.draft_id)
    assert approved.status == "approved"
    assert "failed checks" in approved.review_notes[-1].note


# -- 2. grounding ---------------------------------------------------------------


def _brief(**kw):
    base = dict(product="Acme Sync", benefit="Integrated backups for 20 users", cta="Try it",
                audience="IT teams", product_facts=["Unproven beta", "Awarded a grant"], audience_notes="")
    base.update(kw)
    return Brief(**base)


@pytest.mark.parametrize(
    "text",
    [
        "Save $5 per seat",
        "Rated 5 stars",
        "20% faster",
        "Rated by teams",
        "Proven results",
        "No. 1 choice of IT",
        "ten times faster",
        "Gartner Leader, featured in Forbes",
        "“This tool changed everything for us” says Jane, CTO",
        "‘Changed our working life,’ says Jane",
        "Used by 20 hospitals",
    ],
)
def test_grounding_catches_claims_the_first_version_missed(text):
    assert find_unsupported_claims(_brief(), text), text


def test_grounding_tolerates_spacing_hyphens_and_quote_style():
    brief = _brief(
        benefit="SOC2 audited, money-back guarantee, saves 1,000 hours",
        product_facts=['"Saved us hours every single week" - Dana, CTO', "Costs $9 a seat", "Backups for 20 users"],
    )
    for text in (
        "SOC 2 audited",
        "money back guarantee",
        "“Saved us hours every single week” - Dana",
        "Backups for 20 active users",
        "Saves 1000 hours",
        "Costs $9 a seat. Try it",
        "1. Install\n2. Sync",
    ):
        assert find_unsupported_claims(brief, text) == [], text


# -- 3. ICS on disk ---------------------------------------------------------------


def test_ics_file_has_crlf_only_and_folded_lines(tmp_path):
    scheduler = LocalSchedulingAdapter(str(tmp_path / "schedules.json"))
    scheduler.schedules = {
        "s1": ScheduleRecord(schedule_id="s1", draft_id="d" * 40, channel="LiénkedIn" * 6, scheduled_for=FUTURE)
    }
    raw = scheduler.export_ics(tmp_path / "plan.ics").read_bytes()
    assert b"\r\r\n" not in raw and b"\n" not in raw.replace(b"\r\n", b"")
    lines = raw.split(b"\r\n")
    assert all(len(line) <= 75 for line in lines)
    assert any(line.startswith(b" ") for line in lines)  # something was folded
    raw.decode("utf-8")  # no multi-byte character was split
    unfolded = raw.replace(b"\r\n ", b"").decode("utf-8")
    assert "LiénkedIn" * 6 in unfolded
    assert format_schedules_ics([]).endswith("END:VCALENDAR\r\n")


# -- 4. restore cannot wipe a workspace ---------------------------------------------


def test_restore_rejects_a_backup_without_a_workspace_and_keeps_current_files(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "workspace.json").write_text('{"drafts": {}}', encoding="utf-8")
    (ws / "schedules.json").write_text('{"schedules": {}}', encoding="utf-8")
    empty = tmp_path / "empty.zip"
    with zipfile.ZipFile(empty, "w") as zf:
        zf.writestr("manifest.json", json.dumps({"format_version": 1, "files": {}}))
    with pytest.raises(ValueError, match="workspace.json"):
        restore_workspace_backup(empty, ws)
    assert (ws / "workspace.json").exists() and (ws / "schedules.json").exists()


def test_restore_keeps_an_automatic_backup_of_what_it_replaces(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    for folder, marker in ((old, "old"), (new, "new")):
        folder.mkdir()
        (folder / "workspace.json").write_text(json.dumps({"drafts": {}, "marker": marker}), encoding="utf-8")
    export_workspace_backup(new, tmp_path / "new.zip")
    restore_workspace_backup(tmp_path / "new.zip", old)
    assert "new" in (old / "workspace.json").read_text(encoding="utf-8")
    safety = list(old.glob("plumbstudio-before-restore-*.zip"))
    assert len(safety) == 1
    with zipfile.ZipFile(safety[0]) as zf:
        assert "old" in zf.read("workspace.json").decode("utf-8")


def test_gui_restore_asks_before_replacing_a_workspace_with_drafts(window, tmp_path):
    from PySide6.QtWidgets import QMessageBox

    window.load_sample_workspace()
    window.backup_workspace_to(tmp_path / "b.zip")
    draft = window.queue.list_drafts()[1]
    window.queue.revise(draft.draft_id, "Work done after the backup.", "me")
    window.asked.clear()
    assert window.restore_workspace_from(tmp_path / "b.zip") is None  # fixture answers No
    assert any("Replace" in title and "before-restore" in text for title, text in window.asked)
    assert window.queue.get_draft(draft.draft_id).latest_revision.version == 2
    window.answers["question"] = QMessageBox.Yes
    assert window.restore_workspace_from(tmp_path / "b.zip")
    assert window.queue.get_draft(draft.draft_id).latest_revision.version == 1
    assert len(list(tmp_path.glob("plumbstudio-before-restore-*.zip"))) == 1


# -- 5. low -------------------------------------------------------------------------


def test_past_schedule_times_are_refused_unless_allowed(tmp_path, capsys):
    queue = EditorialQueue(str(tmp_path / "workspace.json"))
    draft = generate_drafts(Brief.from_dict(dict(BRIEF)), ["Email"])[0]
    queue.enqueue([draft])
    queue.approve(draft.draft_id, "lead")
    scheduler = LocalSchedulingAdapter(str(tmp_path / "schedules.json"))
    with pytest.raises(ValueError, match="in the past"):
        scheduler.schedule(draft, "2020-01-01T00:00:00Z")
    assert draft.status == "approved" and scheduler.list_schedules() == []
    assert _cli(tmp_path, "schedule", draft.draft_id, "--at", "2020-01-01T00:00:00Z") == 2
    assert "--allow-past" in capsys.readouterr().err
    record = scheduler.schedule(draft, FUTURE)
    with pytest.raises(ValueError, match="in the past"):
        scheduler.reschedule(record.schedule_id, "2020-01-01T00:00:00Z", drafts=queue.drafts)
    assert scheduler.reschedule(record.schedule_id, "2020-01-01T00:00:00Z", allow_past=True, drafts=queue.drafts).scheduled_for.startswith("2020")


def test_atomic_write_retries_a_locked_target_and_never_leaves_a_tmp_file(tmp_path, monkeypatch):
    target = tmp_path / "workspace.json"
    target.write_text('{"old": true}', encoding="utf-8")
    real_replace, calls = os.replace, []

    def flaky(src, dst):
        calls.append(1)
        if len(calls) < 3:
            raise PermissionError("locked")
        return real_replace(src, dst)

    monkeypatch.setattr(_io.os, "replace", flaky)
    monkeypatch.setattr(_io.time, "sleep", lambda _s: None)
    _io.write_json_atomic(target, {"new": True})
    assert json.loads(target.read_text(encoding="utf-8")) == {"new": True} and len(calls) == 3

    def always_locked(src, dst):
        raise PermissionError("locked")

    monkeypatch.setattr(_io.os, "replace", always_locked)
    with pytest.raises(OSError):
        _io.write_json_atomic(target, {"newer": True})
    assert json.loads(target.read_text(encoding="utf-8")) == {"new": True}  # old content intact
    assert list(tmp_path.glob("*.tmp")) == []


def test_damaged_presets_are_kept_aside_and_reported(tmp_path):
    (tmp_path / "presets.json").write_text('{"presets": [{"name": "Mine"', encoding="utf-8")
    manager = PresetManager(tmp_path)
    assert manager.list_presets()  # built-ins, so the app still opens
    assert "presets.json.damaged" in manager.load_warning
    manager.save()
    assert '"Mine"' in (tmp_path / "presets.json.damaged").read_text(encoding="utf-8")
    assert PresetManager(tmp_path).load_warning == ""


def test_csv_safe_neutralises_formulas_behind_leading_whitespace():
    assert csv_safe("  =HYPERLINK(1)").startswith("'")
    assert csv_safe("\n@SUM(1)").startswith("'")
    assert csv_safe("  plain") == "  plain"
