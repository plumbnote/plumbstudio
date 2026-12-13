"""The suite exit-code convention (README, "Exit codes"): one case per row."""

from __future__ import annotations

import json

import pytest

from plumbstudio import cli
from plumbstudio.generator import generate_drafts
from plumbstudio.models import Brief
from plumbstudio.queue import open_workspace

from test_mvp_hardening import BRIEF, _brief_file, _cli

FUTURE = "2099-01-11T09:00:00Z"


def _draft_id(tmp_path):
    return next(iter(json.loads((tmp_path / "workspace.json").read_text(encoding="utf-8"))["drafts"]))


def test_0_success(tmp_path):
    assert _cli(tmp_path, "generate", _brief_file(tmp_path), "--channels", "Email") == 0
    assert _cli(tmp_path, "approve", _draft_id(tmp_path), "--reviewer", "lead") == 0


def test_1_refused_by_a_rule(tmp_path, capsys):
    assert _cli(tmp_path, "generate", _brief_file(tmp_path), "--channels", "Email") == 0
    draft_id = _draft_id(tmp_path)
    assert _cli(tmp_path, "schedule", draft_id, "--at", FUTURE) == 1  # not approved
    assert _cli(tmp_path, "revise", draft_id, "--body", "Award-winning and 99% better.", "--author", "me") == 0
    assert _cli(tmp_path, "approve", draft_id, "--reviewer", "lead") == 1  # failed check, no --force
    assert _cli(tmp_path, "approve", draft_id, "--reviewer", "lead", "--force") == 0
    assert _cli(tmp_path, "approve", draft_id, "--reviewer", "lead") == 1  # already approved
    err = capsys.readouterr().err
    assert "plumbstudio: error:" in err and "Traceback" not in err


def test_1_mark_posted_all_due_reports_blocked_stale_schedules(tmp_path, capsys):
    queue, scheduler = open_workspace(str(tmp_path / "workspace.json"))
    draft = generate_drafts(Brief.from_dict(dict(BRIEF)), ["Email"])[0]
    queue.enqueue([draft])
    queue.approve(draft.draft_id, "lead")
    record = scheduler.schedule(draft, FUTURE)
    queue.save()
    queue.scheduler = None  # an older writer that did not fail the schedule
    queue.revise(draft.draft_id, "Unapproved copy", "mallory")
    assert _cli(tmp_path, "mark-posted", "--all-due", "--as-of", "2100-01-01T00:00:00Z") == 1
    assert f"Blocked schedule {record.schedule_id}" in capsys.readouterr().err


def test_2_usage_and_bad_input(tmp_path, capsys):
    with pytest.raises(SystemExit) as exc:
        _cli(tmp_path, "no-such-command")
    assert exc.value.code == 2
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert _cli(tmp_path, "generate", str(bad)) == 2
    assert _cli(tmp_path, "generate", str(tmp_path / "missing.json")) == 2
    assert _cli(tmp_path, "inspect", "nope") == 2
    assert _cli(tmp_path, "schedule", "nope", "--at", "not a date") == 2
    err = capsys.readouterr().err
    assert "cannot read brief file" in err and "Traceback" not in err
    # Every one-line error uses the documented prefix, including not-found ids.
    assert _cli(tmp_path, "inspect", "nope") == 2
    assert _cli(tmp_path, "schedule", "nope", "--at", FUTURE) == 2
    assert _cli(tmp_path, "mark-posted") == 2
    lines = capsys.readouterr().err.strip().splitlines()
    assert lines and all(line.startswith("plumbstudio: error:") for line in lines), lines


def test_3_io_failure(tmp_path, monkeypatch, capsys):
    def refuse(*_a, **_k):
        raise PermissionError(13, "Access is denied")

    monkeypatch.setattr("plumbstudio.queue.write_json_atomic", refuse)
    assert _cli(tmp_path, "generate", _brief_file(tmp_path), "--channels", "Email") == 3
    err = capsys.readouterr().err
    assert "Access is denied" in err and "Traceback" not in err


def test_3_workspace_changed_by_another_program(tmp_path, monkeypatch, capsys):
    assert _cli(tmp_path, "generate", _brief_file(tmp_path), "--channels", "Email") == 0
    draft_id = _draft_id(tmp_path)
    real_open = cli.open_workspace

    def open_then_other_program_writes(path):
        pair = real_open(path)
        ws = tmp_path / "workspace.json"
        ws.write_text(ws.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        return pair

    monkeypatch.setattr(cli, "open_workspace", open_then_other_program_writes)
    assert _cli(tmp_path, "revise", draft_id, "--body", "x", "--author", "me") == 3
    assert "changed by another program" in capsys.readouterr().err


def test_3_unexpected_error_is_one_line_unless_debug(tmp_path, monkeypatch, capsys):
    def boom(*_a):
        raise RuntimeError("boom")

    monkeypatch.setattr(cli, "cmd_queue", boom)
    assert _cli(tmp_path, "queue") == 3
    err = capsys.readouterr().err
    assert "unexpected internal error" in err and "Traceback" not in err
    assert cli.main(["--debug", "--workspace", str(tmp_path / "workspace.json"), "queue"]) == 3
    assert "Traceback" in capsys.readouterr().err
    monkeypatch.setenv("PLUMB_DEBUG", "1")
    assert _cli(tmp_path, "queue") == 3
    assert "Traceback" in capsys.readouterr().err


def test_130_interrupted(tmp_path, monkeypatch, capsys):
    def interrupt(*_a):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "cmd_queue", interrupt)
    assert _cli(tmp_path, "queue") == 130
    assert "interrupted" in capsys.readouterr().err
