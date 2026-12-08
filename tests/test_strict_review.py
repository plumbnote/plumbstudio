"""Regressions for the strict review (PST-xx IDs in the test names)."""

from __future__ import annotations

import json

import pytest

from plumbstudio.exporter import export_campaign_html, export_campaign_markdown
from plumbstudio.generator import generate_drafts
from plumbstudio.models import Brief
from plumbstudio.queue import open_workspace
from plumbstudio.scheduler import STALE_ERROR, LocalSchedulingAdapter

from test_mvp_hardening import BRIEF, _brief_file, _cli, window  # noqa: F401  (window is a fixture)

FUTURE = "2099-01-11T09:00:00Z"
UNAPPROVED = "Totally new unapproved copy with 99% uptime guaranteed"


def _scheduled(tmp_path):
    queue, scheduler = open_workspace(str(tmp_path / "workspace.json"))
    draft = generate_drafts(Brief.from_dict(dict(BRIEF)), ["Email"])[0]
    queue.enqueue([draft])
    queue.approve(draft.draft_id, "lead")
    record = scheduler.schedule(draft, FUTURE)
    queue.save()
    return queue, scheduler, draft, record


# -- PST-02: a revision invalidates its schedule, in the core -------------------


def test_pst02_revising_a_scheduled_draft_fails_its_schedule(tmp_path):
    queue, scheduler, draft, record = _scheduled(tmp_path)
    queue.revise(draft.draft_id, UNAPPROVED, "mallory")
    assert record.status == "failed" and record.error == STALE_ERROR
    # Saved, so another process sees it too.
    assert LocalSchedulingAdapter(str(scheduler.workspace_path)).schedules[record.schedule_id].status == "failed"


def test_pst02_request_changes_also_fails_the_schedule(tmp_path):
    queue, _scheduler, draft, record = _scheduled(tmp_path)
    queue.request_changes(draft.draft_id, "lead", "Not yet")
    assert record.status == "failed"


def test_pst02_mark_posted_refuses_a_stale_revision_even_without_pairing(tmp_path):
    queue, scheduler, draft, record = _scheduled(tmp_path)
    queue.scheduler = None  # an unpaired caller must still not get past the core
    queue.revise(draft.draft_id, UNAPPROVED, "mallory")
    assert record.status == "scheduled"
    with pytest.raises(ValueError, match="no longer approved"):
        scheduler.mark_delivered(record.schedule_id, drafts=queue.drafts)
    assert record.status == "failed" and draft.status == "awaiting_review"
    assert scheduler.deliver_due("2100-01-01T00:00:00Z", drafts=queue.drafts) == []
    with pytest.raises(ValueError, match="no longer approved"):
        scheduler.reschedule(record.schedule_id, FUTURE, drafts=queue.drafts)


def test_pst02_cli_revise_then_mark_posted_never_delivers_unapproved_copy(tmp_path, capsys):
    assert _cli(tmp_path, "generate", _brief_file(tmp_path), "--channels", "Email") == 0
    draft_id = next(iter(json.loads((tmp_path / "workspace.json").read_text(encoding="utf-8"))["drafts"]))
    assert _cli(tmp_path, "approve", draft_id, "--reviewer", "lead") == 0
    assert _cli(tmp_path, "schedule", draft_id, "--at", FUTURE) == 0
    assert _cli(tmp_path, "revise", draft_id, "--body", UNAPPROVED, "--author", "mallory") == 0
    capsys.readouterr()
    assert _cli(tmp_path, "mark-posted", "--all-due", "--as-of", "2100-01-01T00:00:00Z") == 0
    assert "No due schedules" in capsys.readouterr().out
    assert _cli(tmp_path, "schedules") == 0
    assert "[failed]" in capsys.readouterr().out
    assert _cli(tmp_path, "queue") == 0
    assert "[awaiting_review]" in capsys.readouterr().out


def test_pst02_mark_posted_marks_the_draft_delivered(tmp_path):
    queue, scheduler, draft, record = _scheduled(tmp_path)
    scheduler.mark_delivered(record.schedule_id, drafts=queue.drafts)
    assert record.status == "delivered" and draft.status == "delivered"


# -- PST-03: exports hand off the approved copy ---------------------------------


def test_pst03_export_flags_unapproved_copy_and_prefers_the_approved_revision(tmp_path):
    queue, _scheduler, draft, _record = _scheduled(tmp_path)
    assert "Not approved" not in export_campaign_markdown(queue.list_drafts())
    queue.revise(draft.draft_id, UNAPPROVED, "mallory")
    md = export_campaign_markdown(queue.list_drafts())
    assert "**Not approved: do not post this copy.**" in md
    assert "Not approved: do not post this copy." in export_campaign_html(queue.list_drafts())
    # A hand-edited file with an older approval still exports the approved text.
    draft.approved_revision, draft.status = 1, "approved"
    md = export_campaign_markdown(queue.list_drafts())
    assert UNAPPROVED not in md and "newer v2 is not approved" in md


# -- PST-07: no duplicate schedules ----------------------------------------------


def test_pst07_reapproving_a_scheduled_draft_is_refused(tmp_path):
    queue, scheduler, draft, _record = _scheduled(tmp_path)
    with pytest.raises(ValueError, match="already scheduled"):
        queue.approve(draft.draft_id, "lead")
    draft.status = "approved"  # e.g. an undo that restored only the queue
    with pytest.raises(ValueError, match="already scheduled"):
        scheduler.schedule(draft, "2099-02-01T09:00:00Z")
    assert len(scheduler.list_schedules(status="scheduled")) == 1


def test_pst07_a_new_approved_revision_supersedes_the_old_schedule(tmp_path):
    queue, scheduler, draft, old = _scheduled(tmp_path)
    queue.scheduler = None
    queue.revise(draft.draft_id, "Field teams: Preview the field guide. Field Notes Kit.", "ed")
    queue.approve(draft.draft_id, "lead", allow_failed=True)
    new = scheduler.schedule(draft, "2099-02-01T09:00:00Z")
    assert old.status == "failed" and new.status == "scheduled" and new.revision == 2


# -- PST-08: GUI bulk schedule goes through the same checks -----------------------


def test_pst08_bulk_schedule_skips_stale_drafts_and_never_revives_failed_records(window):
    queue, scheduler = window.queue, window.scheduler
    draft = generate_drafts(Brief.from_dict(dict(BRIEF)), ["Email"])[0]
    queue.enqueue([draft])
    queue.approve(draft.draft_id, "lead")
    record = scheduler.schedule(draft, FUTURE)
    queue.revise(draft.draft_id, UNAPPROVED, "mallory")
    assert record.status == "failed"
    updated = window.draft_view.bulk_reschedule([draft.draft_id], when="2099-03-01T09:00:00Z")
    assert updated == 0 and window.draft_view.bulk_skipped == 1
    assert record.status == "failed"


# -- PST-09: exports never overwrite workspace data -------------------------------


def test_pst09_exports_refuse_live_data_files(tmp_path):
    queue, scheduler, _draft, _record = _scheduled(tmp_path)
    for target in (scheduler.workspace_path, queue.workspace_path):
        before = target.read_bytes()
        with pytest.raises(ValueError, match="PlumbStudio data file"):
            scheduler.export_json(target)
        assert target.read_bytes() == before
    custom, custom_scheduler = open_workspace(str(tmp_path / "campaign.json"))
    custom.save()
    with pytest.raises(ValueError, match="PlumbStudio data file"):
        custom_scheduler.export_csv(tmp_path / "campaign.json")
    # An ordinary export name, even reused, is fine.
    scheduler.export_json(tmp_path / "schedule-export.json")
    scheduler.export_json(tmp_path / "schedule-export.json")
