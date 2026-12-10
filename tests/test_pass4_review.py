"""Bugs found in the pass-4 review. Each test failed before its fix."""

from __future__ import annotations

import json

import pytest

from plumbstudio._io import StaleFileError
from plumbstudio.generator import find_unsupported_claims, generate_drafts, run_guideline_checks
from plumbstudio.models import BrandGuidelines, Brief

from test_mvp_hardening import BRIEF, _cli, window  # noqa: F401  (window is a fixture)
from test_strict_review import FUTURE, _generate_with, _other_program_edits, _Reply, _scheduled


def test_reschedule_never_revives_a_second_open_schedule_for_the_same_revision(tmp_path):
    queue, scheduler, draft, first = _scheduled(tmp_path)
    queue.request_changes(draft.draft_id, "lead", "Not yet")  # fails the first schedule
    queue.approve(draft.draft_id, "lead")  # the same revision is approved again
    second = scheduler.schedule(draft, FUTURE)
    with pytest.raises(ValueError, match="already scheduled"):
        scheduler.reschedule(first.schedule_id, "2099-02-01T09:00:00Z", drafts=queue.drafts)
    assert first.status == "failed" and second.status == "scheduled"


def test_mark_posted_with_a_bad_as_of_date_writes_nothing(tmp_path, capsys):
    queue, scheduler, draft, record = _scheduled(tmp_path)
    draft.approved_revision = None  # e.g. a hand-edited workspace: the open schedule is now stale
    queue.save()
    before = scheduler.workspace_path.read_bytes()
    assert _cli(tmp_path, "mark-posted", "--all-due", "--as-of", "tomorrow") == 2
    assert "Invalid date/time" in capsys.readouterr().err
    assert scheduler.workspace_path.read_bytes() == before


def test_providers_json_follows_a_tilde_plumbnote_home(tmp_path, monkeypatch):
    from plumbstudio.providers import default_providers_path

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("PLUMBNOTE_HOME", "~/pn")
    assert default_providers_path() == tmp_path / "pn" / "providers.json"


def test_a_json_escaped_key_in_the_model_reply_is_still_redacted(tmp_path, monkeypatch):
    content = '{"body": "Key: \\u0073k-secret-sentinel", "subject": "Hi"}'  # a JSON-escaped "s"
    reply = json.dumps({"choices": [{"message": {"content": content}}]}).encode()
    copy, failures, _template = _generate_with(monkeypatch, tmp_path, lambda request, timeout: _Reply(reply))
    assert not failures
    assert "sk-secret-sentinel" not in json.dumps(copy) and "[redacted]" in json.dumps(copy)


def test_everyday_halves_are_not_claims_but_halving_still_is():
    brief = Brief.from_dict({**BRIEF})
    assert find_unsupported_claims(brief, "Set up in half an hour; half the team uses it") == []
    assert find_unsupported_claims(brief, "It cuts costs in half") == ["in half"]
    assert find_unsupported_claims(brief, "Half the cost of a tablet") == ["Half the cost"]


def test_banned_terms_catch_simple_word_forms():
    brief = Brief.from_dict({**BRIEF})
    brief.brand = BrandGuidelines(banned_terms=["guarantee", "ass"])
    check = next(c for c in run_guideline_checks(brief, "Email", "Results guaranteed") if c.rule == "banned_terms")
    assert not check.passed
    ok = next(c for c in run_guideline_checks(brief, "Email", "our classic class") if c.rule == "banned_terms")
    assert ok.passed


def test_undo_after_another_program_changed_the_schedules_keeps_both_files(window):
    queue, scheduler = window.queue, window.scheduler
    draft = generate_drafts(Brief.from_dict(dict(BRIEF)), ["Email"])[0]
    queue.enqueue([draft])
    queue.approve(draft.draft_id, "lead")
    assert window.draft_view.bulk_reschedule([draft.draft_id], when="2099-03-01T09:00:00Z") == 1
    _other_program_edits(queue.workspace_path.parent, scheduler.workspace_path.name)
    workspace_before = queue.workspace_path.read_bytes()
    count = window.undo_stack.count()
    window.undo()
    assert queue.workspace_path.read_bytes() == workspace_before  # nothing half-written
    assert window.undo_stack.count() == count - 1  # the step is dropped, as for an in-app change
    assert queue.drafts[draft.draft_id].status == "scheduled"


def test_bulk_schedule_stopped_by_a_stale_file_keeps_an_undo_step_and_says_what_was_done(window, monkeypatch):
    from plumbstudio.scheduler import LocalSchedulingAdapter

    queue, scheduler = window.queue, window.scheduler
    drafts = generate_drafts(Brief.from_dict(dict(BRIEF)), ["Email", "Social"])
    queue.enqueue(drafts)
    for draft in drafts:
        queue.approve(draft.draft_id, "lead")
    real_schedule = LocalSchedulingAdapter.schedule

    def schedule_then_another_program_saves(self, draft, *args, **kwargs):
        record = real_schedule(self, draft, *args, **kwargs)
        _other_program_edits(queue.workspace_path.parent, scheduler.workspace_path.name)
        return record

    monkeypatch.setattr(LocalSchedulingAdapter, "schedule", schedule_then_another_program_saves)
    count = window.undo_stack.count()
    with pytest.raises(StaleFileError, match="Scheduled 1 draft"):
        window.draft_view.bulk_reschedule([d.draft_id for d in drafts], when="2099-03-01T09:00:00Z")
    assert window.undo_stack.count() == count + 1


def test_campaign_export_to_a_data_file_shows_a_warning_not_a_crash(window, monkeypatch):
    from PySide6.QtWidgets import QFileDialog, QMessageBox

    window.queue.enqueue(generate_drafts(Brief.from_dict(dict(BRIEF)), ["Email"]))  # workspace.json exists
    target = str(window.queue.workspace_path)
    before = window.queue.workspace_path.read_bytes()
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (target, ""))
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda _parent, title, text: warnings.append(title))
    window._export_campaign_markdown_dialog()
    window._export_campaign_html_dialog()
    window.draft_view._bulk_export_dialog()
    assert window.queue.workspace_path.read_bytes() == before
    assert warnings == ["Export failed", "Export failed", "Bulk export failed"]
