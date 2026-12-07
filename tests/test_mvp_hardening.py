"""Reliability, grounding, export-safety and honesty checks added for the MVP hardening pass."""

from __future__ import annotations

import csv
import json
import subprocess
import sys

import pytest

from plumbstudio import _io, providers
from plumbstudio.cli import main as cli_main
from plumbstudio.generator import (
    DEFAULT_CHANNELS,
    find_unsupported_claims,
    generate_drafts,
)
from plumbstudio.models import Brief, ScheduleRecord, status_label
from plumbstudio.queue import EditorialQueue
from plumbstudio.scheduler import (
    MANUAL_RECEIPT,
    LocalSchedulingAdapter,
    csv_safe,
    format_schedules_ics,
)
from plumbstudio.templates import list_starter_templates

BRIEF = {
    "product": "Field Notes Kit",
    "benefit": "Capture site observations in one pocket notebook.",
    "cta": "Preview the field guide.",
    "audience": "Field teams",
    "product_facts": ["Weather-resistant cover", "Holds 48 grid pages"],
}


def _approved_draft(tmp_path):
    queue = EditorialQueue(str(tmp_path / "workspace.json"))
    draft = generate_drafts(Brief.from_dict(dict(BRIEF)), ["Email"])[0]
    queue.enqueue([draft])
    queue.approve(draft.draft_id, "lead")
    return queue, draft


def _cli(tmp_path, *args):
    return cli_main(["--workspace", str(tmp_path / "workspace.json"), *args])


def _brief_file(tmp_path):
    path = tmp_path / "brief.json"
    path.write_text(json.dumps(BRIEF), encoding="utf-8")
    return str(path)


# -- reliability ------------------------------------------------------------


def test_schedule_rejects_an_invalid_time_and_normalises_a_valid_one(tmp_path):
    _queue, draft = _approved_draft(tmp_path)
    scheduler = LocalSchedulingAdapter(str(tmp_path / "schedules.json"))
    with pytest.raises(ValueError, match="Invalid date/time"):
        scheduler.schedule(draft, "garbage")
    assert scheduler.list_schedules() == []
    assert draft.status == "approved"
    record = scheduler.schedule(draft, "2026-12-01T12:00:00+02:00")
    assert record.scheduled_for == "2026-12-01T10:00:00Z"


def test_due_run_skips_unreadable_times_and_never_claims_sending(tmp_path):
    scheduler = LocalSchedulingAdapter(str(tmp_path / "schedules.json"))
    scheduler.schedules = {
        "bad": ScheduleRecord(schedule_id="bad", scheduled_for="garbage"),
        "due": ScheduleRecord(schedule_id="due", scheduled_for="2020-01-01T00:00:00"),
    }
    marked = scheduler.deliver_due()
    assert [r.schedule_id for r in marked] == ["due"]
    assert scheduler.schedules["bad"].status == "scheduled"
    assert marked[0].receipt == MANUAL_RECEIPT and "nothing was sent" in MANUAL_RECEIPT
    assert status_label("delivered") == "Marked posted"


def test_damaged_workspace_is_reported_not_crashed(tmp_path, capsys):
    (tmp_path / "workspace.json").write_text("{bad", encoding="utf-8")
    with pytest.raises(ValueError, match="damaged"):
        EditorialQueue(str(tmp_path / "workspace.json"))
    assert _cli(tmp_path, "queue") == 2
    err = capsys.readouterr().err
    assert "plumbstudio: error:" in err and "Traceback" not in err
    assert (tmp_path / "workspace.json").read_text(encoding="utf-8") == "{bad"


def test_wrong_shaped_workspace_is_refused(tmp_path):
    (tmp_path / "workspace.json").write_text('{"drafts": {"x": {"nope": 1}}}', encoding="utf-8")
    with pytest.raises(ValueError, match="not a PlumbStudio workspace"):
        EditorialQueue(str(tmp_path / "workspace.json"))


def test_failed_save_keeps_the_previous_file(tmp_path):
    target = tmp_path / "workspace.json"
    _io.write_json_atomic(target, {"drafts": {}})
    with pytest.raises(TypeError):
        _io.write_json_atomic(target, {"drafts": object()})
    assert json.loads(target.read_text(encoding="utf-8")) == {"drafts": {}}


def test_cli_missing_brief_file_is_an_actionable_error(tmp_path, capsys):
    assert _cli(tmp_path, "generate", str(tmp_path / "nope.json")) == 2
    assert "nope.json" in capsys.readouterr().err


def test_module_entry_point_returns_the_exit_code(tmp_path):
    result = subprocess.run(
        [sys.executable, "-m", "plumbstudio", "--workspace", str(tmp_path / "w.json"), "inspect", "nope"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1


def test_cli_custom_workspace_name_keeps_schedules_in_their_own_file(tmp_path, capsys):
    workspace = tmp_path / "campaign.json"
    args = ["--workspace", str(workspace)]
    assert cli_main([*args, "generate", _brief_file(tmp_path), "--channels", "Email"]) == 0
    draft_id = next(iter(EditorialQueue(str(workspace)).drafts))
    assert cli_main([*args, "approve", draft_id, "--reviewer", "lead"]) == 0
    assert cli_main([*args, "schedule", draft_id, "--at", "2026-12-01T10:00:00Z"]) == 0
    capsys.readouterr()
    assert "drafts" in json.loads(workspace.read_text(encoding="utf-8"))
    assert (tmp_path / "campaign.schedules.json").is_file()


# -- grounding --------------------------------------------------------------


def test_offline_templates_only_use_the_brief():
    for template in list_starter_templates():
        brief = Brief.from_dict(template["brief"])
        for draft in generate_drafts(brief, DEFAULT_CHANNELS):
            revision = draft.latest_revision
            text = f"{revision.subject or ''}\n{revision.body}"
            assert find_unsupported_claims(brief, text) == [], (template["id"], draft.channel)
            assert [c.rule for c in revision.checks if not c.passed] == [], (template["id"], draft.channel)
            assert brief.brand.voice not in revision.body  # the voice is a setting, not copy
            assert "  " not in revision.body


def test_template_facts_are_punctuated_and_social_stays_in_limit():
    brief = Brief.from_dict({**BRIEF, "product_facts": ["Fact one", "Fact two " * 40]})
    social = generate_drafts(brief, ["Social"])[0].latest_revision.body
    assert social.endswith("Fact one.") and len(social) <= 280
    email = generate_drafts(brief, ["Email"])[0].latest_revision.body
    assert "- Fact one\n" in email


def test_unsupported_claims_are_found_and_supported_ones_are_not():
    brief = Brief.from_dict(dict(BRIEF))
    found = find_unsupported_claims(
        brief,
        'Now 50% faster and ISO 9001 certified. Rated #1. "Best notebook I ever owned" - Maria. '
        "Holds 48 grid pages. Follow 3 steps.",
    )
    assert {"50%", "ISO 9001", "certified", "#1", "attributed quote"} <= set(found)
    assert "48" not in found and "3" not in found
    certified = Brief.from_dict({**BRIEF, "product_facts": ["ISO 9001 certified plant"]})
    assert find_unsupported_claims(certified, "Made in an ISO 9001 certified plant.") == []


def test_ai_prompt_forbids_invention_and_ai_copy_is_post_checked(monkeypatch):
    brief = Brief.from_dict(dict(BRIEF))
    assert providers.GROUNDING_RULE in providers._copy_prompt(brief, "Email")
    invented = (
        "Meet Field Notes Kit. Trusted by 10,000 crews and award-winning. Preview the field guide.",
        "Meet Field Notes Kit",
    )
    monkeypatch.setattr(providers, "_try_generate", lambda *a, **k: invented)
    draft = generate_drafts(brief, ["Email"], use_ai=True)[0]
    check = next(c for c in draft.latest_revision.checks if c.rule == "unsupported_claims")
    assert not check.passed
    assert "10,000" in check.detail and "award-winning" in check.detail


def test_cli_revise_is_checked_against_the_saved_brief(tmp_path, capsys):
    assert _cli(tmp_path, "generate", _brief_file(tmp_path), "--channels", "Email") == 0
    queue = EditorialQueue(str(tmp_path / "workspace.json"))
    draft_id = next(iter(queue.drafts))
    assert _cli(tmp_path, "revise", draft_id, "--body", "Loved by 99% of users.", "--author", "me") == 0
    capsys.readouterr()
    failed = {
        c.rule
        for c in EditorialQueue(str(tmp_path / "workspace.json")).get_draft(draft_id).latest_revision.checks
        if not c.passed
    }
    assert {"unsupported_claims", "required_cta", "required_product"} <= failed


def test_revision_without_a_brief_does_not_pretend_to_pass(tmp_path):
    queue, draft = _approved_draft(tmp_path)  # this helper never saves the brief
    revised = queue.revise(draft.draft_id, "New copy", "me")
    rules = {c.rule: c for c in revised.latest_revision.checks}
    assert not rules["brief_reference"].passed
    assert "required_product" not in rules and "required_cta" not in rules
