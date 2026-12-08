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
    record = scheduler.schedule(draft, "2099-12-01T12:00:00+02:00")
    assert record.scheduled_for == "2099-12-01T10:00:00Z"


def test_due_run_skips_unreadable_times_and_never_claims_sending(tmp_path):
    queue, draft = _approved_draft(tmp_path)
    draft.status = "scheduled"
    scheduler = LocalSchedulingAdapter(str(tmp_path / "schedules.json"))
    scheduler.schedules = {
        "bad": ScheduleRecord(schedule_id="bad", draft_id=draft.draft_id, revision=1, scheduled_for="garbage"),
        "due": ScheduleRecord(schedule_id="due", draft_id=draft.draft_id, revision=1, scheduled_for="2020-01-01T00:00:00"),
    }
    marked = scheduler.deliver_due(drafts=queue.drafts)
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
    assert cli_main([*args, "schedule", draft_id, "--at", "2099-12-01T10:00:00Z"]) == 0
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
        "Holds 48 grid pages.\n1. Open it",
    )
    assert {"50%", "ISO 9001", "certified", "#1", "quoted text"} <= set(found)
    assert not any(item.startswith(("48", "1")) for item in found)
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


# -- exports ----------------------------------------------------------------


def test_csv_export_neutralises_formula_cells(tmp_path):
    scheduler = LocalSchedulingAdapter(str(tmp_path / "schedules.json"))
    scheduler.schedules = {
        "s1": ScheduleRecord(
            schedule_id="s1",
            channel='=HYPERLINK("http://evil.example","Email")',
            scheduled_for="2099-12-01T10:00:00Z",
            error="@SUM(1+1)",
            receipt="-2+3",
        )
    }
    with open(scheduler.export_csv(tmp_path / "out.csv"), newline="", encoding="utf-8") as handle:
        row = next(csv.DictReader(handle))
    assert row["channel"].startswith("'=") and row["error"].startswith("'@") and row["receipt"].startswith("'-")
    assert row["revision"] == "0"  # numbers are left alone
    assert csv_safe("plain text") == "plain text"


def test_ics_export_cannot_be_broken_out_of_by_field_content():
    ics = format_schedules_ics(
        [
            ScheduleRecord(
                schedule_id="s1\r\nATTENDEE:mailto:evil@example.com",
                draft_id="d1",
                channel="Email\r\nEND:VEVENT\r\nBEGIN:VEVENT\r\nSUMMARY:Injected",
                scheduled_for="2099-12-01T10:00:00Z",
            ),
            ScheduleRecord(schedule_id="s2", scheduled_for="not a date"),
        ]
    )
    lines = ics.split("\r\n")
    assert lines.count("BEGIN:VEVENT") == 1 and lines.count("END:VEVENT") == 1
    assert not any(line.startswith(("ATTENDEE", "SUMMARY:Injected")) for line in lines)
    assert all("\r" not in line and "\n" not in line for line in lines)
    assert "does not post" in ics.replace("\r\n ", "")  # unfold (RFC 5545 3.1)


def test_markdown_export_contains_user_text(tmp_path):
    from plumbstudio.exporter import export_campaign_markdown

    queue, draft = _approved_draft(tmp_path)
    queue.revise(
        draft.draft_id,
        "Hello\n## Schedule\n| a | b |\n<script>alert(1)</script>",
        author="me`\n# Owned",
        subject="Subject | with pipe\n# heading",
    )
    draft.channel = "Email | x\n# Injected"
    md = export_campaign_markdown(queue.list_drafts(), [ScheduleRecord(channel="A|B\nC", scheduled_for="x|y")])
    lines = md.splitlines()
    assert [line for line in lines if line.startswith("# ")] == ["# PlumbStudio Campaign Export"]
    assert lines.count("## Schedule") == 1
    assert "> ## Schedule" in lines and "<script>" not in md
    row = next(line for line in lines if line.startswith("| `"))
    assert row.count(" | ") == 6  # injected pipes are escaped, the table keeps 7 columns


def test_cli_export_writes_each_format_and_protects_the_workspace(tmp_path, capsys):
    assert _cli(tmp_path, "generate", _brief_file(tmp_path)) == 0
    for name in ("c.md", "c.html", "c.ics", "c.csv", "c.json"):
        assert _cli(tmp_path, "export", str(tmp_path / "out" / name)) == 0
        assert (tmp_path / "out" / name).stat().st_size > 0
    before = (tmp_path / "workspace.json").read_bytes()
    assert _cli(tmp_path, "export", str(tmp_path / "workspace.json")) == 2
    assert _cli(tmp_path, "export", str(tmp_path / "c.exe")) == 2
    capsys.readouterr()
    assert (tmp_path / "workspace.json").read_bytes() == before


# -- backup / restore -------------------------------------------------------


def test_backup_round_trip_restores_drafts_schedules_and_briefs(tmp_path):
    from plumbstudio.backup import export_workspace_backup, restore_workspace_backup
    from plumbstudio.brief_store import find_saved_brief

    src = tmp_path / "src" / ".plumbstudio"
    args = ["--workspace", str(src / "workspace.json")]
    assert cli_main([*args, "generate", _brief_file(tmp_path), "--channels", "Email", "Social"]) == 0
    queue = EditorialQueue(str(src / "workspace.json"))
    draft_id = next(iter(queue.drafts))
    assert cli_main([*args, "approve", draft_id, "--reviewer", "lead"]) == 0
    assert cli_main([*args, "schedule", draft_id, "--at", "2099-12-01T10:00:00Z"]) == 0
    export_workspace_backup(src, tmp_path / "b.zip")

    dst = tmp_path / "dst" / ".plumbstudio"
    restore_workspace_backup(tmp_path / "b.zip", dst)
    restored = EditorialQueue(str(dst / "workspace.json"))
    assert restored.get_draft(draft_id).status == "scheduled"
    assert len(restored.drafts) == 2
    assert len(LocalSchedulingAdapter(str(dst / "schedules.json")).list_schedules()) == 1
    brief = find_saved_brief(dst / "workspace.json", restored.get_draft(draft_id).brief_id)
    assert brief is not None and brief.product == BRIEF["product"]


def test_restore_of_a_corrupted_or_hostile_archive_changes_nothing(tmp_path):
    import zipfile

    from plumbstudio.backup import export_workspace_backup, restore_workspace_backup

    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "workspace.json").write_text('{"drafts": {}}', encoding="utf-8")
    export_workspace_backup(ws, tmp_path / "good.zip")
    (ws / "workspace.json").write_text('{"drafts": {}, "mine": 1}', encoding="utf-8")
    current = (ws / "workspace.json").read_bytes()

    truncated = tmp_path / "truncated.zip"
    truncated.write_bytes((tmp_path / "good.zip").read_bytes()[:60])
    garbage = tmp_path / "garbage.zip"
    garbage.write_bytes(b"this is not a zip file")
    slip = tmp_path / "slip.zip"
    with zipfile.ZipFile(slip, "w") as zf:
        zf.writestr("workspace.json", '{"drafts": {}}')
        zf.writestr("../../escaped.txt", "x")
        zf.writestr("manifest.json", json.dumps({"format_version": 1, "files": {}}))
    sneaky = tmp_path / "sneaky.zip"  # manifest names a file outside the allowlist
    with zipfile.ZipFile(sneaky, "w") as zf:
        zf.writestr("sub/evil.json", "{}")
        zf.writestr("manifest.json", json.dumps({"format_version": 1, "files": {"sub/evil.json": "0" * 64}}))

    for archive in (truncated, garbage, slip, sneaky):
        with pytest.raises(ValueError):
            restore_workspace_backup(archive, ws)
        assert (ws / "workspace.json").read_bytes() == current
    assert not (tmp_path / "escaped.txt").exists() and not (tmp_path.parent / "escaped.txt").exists()
    assert sorted(p.name for p in ws.iterdir()) == ["workspace.json"]


# -- desktop app ------------------------------------------------------------


@pytest.fixture
def window(tmp_path, monkeypatch):
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication, QMessageBox

    from plumbstudio.ui.main_window import PlumbStudioMainWindow

    QApplication.instance() or QApplication([])
    asked = []
    answers = {"question": QMessageBox.No}
    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda _p, title, text, *a, **k: asked.append((title, text)) or answers.get(title, answers["question"]),
    )
    monkeypatch.setattr(QMessageBox, "information", lambda _p, title, text, *a, **k: asked.append((title, text)))
    monkeypatch.setattr(QMessageBox, "warning", lambda _p, title, text, *a, **k: asked.append((title, text)))
    win = PlumbStudioMainWindow(
        workspace_path=str(tmp_path / "workspace.json"),
        providers_path=tmp_path / "providers.json",
        settings_path=tmp_path / "settings.json",
        ui_state_path=tmp_path / "ui_state.ini",
    )
    win.asked, win.answers = asked, answers
    yield win
    win.draft_view._loaded = win.draft_view._editor_text()  # no "unsaved changes" prompt on close
    win.close()


def _visible_texts(widget):
    from PySide6.QtWidgets import QAbstractButton, QGroupBox, QLabel

    texts = [w.text() for w in widget.findChildren(QAbstractButton)]
    texts += [w.text() for w in widget.findChildren(QLabel)]
    texts += [w.title() for w in widget.findChildren(QGroupBox)]
    return [t for t in texts if t]


def test_nothing_in_the_app_claims_to_deliver_or_publish(window):
    window.load_sample_workspace()
    record = window.scheduler.list_schedules()[0]
    window.schedule_view.table.selectRow(0)
    window.schedule_view._mark_delivered()
    texts = _visible_texts(window) + [window.nav_list.item(i).text() for i in range(window.nav_list.count())]
    texts += [window.schedule_view.table.item(0, c).text() for c in range(window.schedule_view.table.columnCount())]
    texts += [c.title + " " + c.subtitle for c in window.build_palette_commands()]
    texts.append(window.status_label.text())
    offenders = [t for t in texts if "deliver" in t.lower()]
    assert offenders == []
    assert "does not publish" in window.schedule_view.publish_note.text()
    assert window.schedule_view.table.item(0, 4).text() == "Marked posted"
    assert window.scheduler.schedules[record.schedule_id].receipt == MANUAL_RECEIPT


def test_buttons_that_need_a_draft_or_a_selection_are_disabled_without_one(window):
    drafts, schedule = window.draft_view, window.schedule_view
    for button in (drafts.bulk_approve_btn, drafts.bulk_reschedule_btn, drafts.bulk_export_btn,
                   drafts.hygiene_fix_btn, drafts.approve_btn, drafts.request_changes_btn,
                   drafts.save_revision_btn, schedule.schedule_btn, schedule.mark_delivered_btn,
                   schedule.reschedule_btn):
        assert not button.isEnabled(), button.text()
    window.load_sample_workspace()
    drafts.select_draft(window.queue.list_drafts()[1].draft_id)
    assert drafts.bulk_approve_btn.isEnabled() and drafts.hygiene_fix_btn.isEnabled()
    schedule.table.selectRow(0)
    assert schedule.reschedule_btn.isEnabled() and schedule.mark_delivered_btn.isEnabled()


def test_sample_data_is_labelled_and_never_merged_into_real_work_unasked(window):
    from plumbstudio.templates import SAMPLE_REVIEWER

    assert window._load_sample_interactive() == 3  # empty workspace: no prompt needed
    assert window.asked == []
    approved = [d for d in window.queue.list_drafts() if d.approved_by]
    assert approved and all(d.approved_by == SAMPLE_REVIEWER for d in approved)
    assert window._load_sample_interactive() == 0  # has drafts now: asked, answered No
    assert window.asked and "sample" in window.asked[-1][1].lower()
    assert len(window.queue.list_drafts()) == 3


def test_bulk_approve_skips_drafts_with_failed_checks(window):
    window.load_sample_workspace()
    pending = [d for d in window.queue.list_drafts() if d.status == "awaiting_review"]
    bad, good = pending[0], pending[1]
    window.queue.revise(bad.draft_id, "Award-winning and 99% better.", "me")
    assert window.draft_view.bulk_approve([bad.draft_id, good.draft_id], reviewer="lead") == 1
    assert window.draft_view.bulk_skipped_failed == 1
    assert window.queue.get_draft(bad.draft_id).status == "awaiting_review"
    assert window.queue.get_draft(good.draft_id).status == "approved"


def test_investor_journey_through_the_real_widgets(window, tmp_path):
    """Brief -> generate -> revise -> compare -> approve -> schedule -> export, by clicking."""
    from PySide6.QtWidgets import QApplication, QMessageBox

    brief, drafts, schedule = window.brief_view, window.draft_view, window.schedule_view
    brief.product_input.setText("Field Notes Kit")
    brief.audience_input.setText("Field teams")
    brief.benefit_input.setText("Capture site observations in one pocket notebook.")
    brief.cta_input.setText("Preview the field guide.")
    brief.product_facts_input.setPlainText("Weather-resistant cover\nHolds 48 grid pages")
    for channel in DEFAULT_CHANNELS:
        brief._channel_checks[channel].setChecked(True)
    assert not brief.ai_toggle.isChecked()  # offline by default
    brief.generate_btn.click()
    assert window.stack.currentWidget().widget() is drafts
    assert {d.channel for d in window.queue.list_drafts()} == set(DEFAULT_CHANNELS)

    social = next(d for d in window.queue.list_drafts() if d.channel == "Social")
    drafts.select_draft(social.draft_id)
    drafts.author_input.setText("Ada")
    drafts.body_input.setPlainText("Field teams: now 3x faster. Discover Field Notes Kit. Preview the field guide.")
    drafts.save_revision_btn.click()
    shown = [drafts.compliance_list.item(i).text() for i in range(drafts.compliance_list.count())]
    assert shown[0].startswith("FAIL · unsupported claims") and "3x" in shown[0]
    drafts.approve_btn.click()  # failed check -> asks; the fixture answers No
    assert window.queue.get_draft(social.draft_id).status == "awaiting_review"
    assert window.asked[-1][0] == "Failed checks"

    drafts.body_input.setPlainText("Field teams: Capture site observations. Discover Field Notes Kit. Preview the field guide.")
    drafts.save_revision_btn.click()
    drafts.revision_list.setCurrentRow(2)
    assert "+Field teams: Capture site observations." in drafts.current_diff_text()
    drafts.approve_btn.click()
    approved = window.queue.get_draft(social.draft_id)
    assert approved.status == "approved" and approved.approved_by == "Ada" and approved.approved_revision == 3

    window.nav_list.setCurrentRow(2)
    assert schedule.schedule_btn.isEnabled()
    schedule.schedule_btn.click()
    assert window.queue.get_draft(social.draft_id).status == "scheduled"
    assert schedule.table.rowCount() == 1 and schedule.table.item(0, 4).text() == "Scheduled"

    schedule.export_ics(tmp_path / "plan.ics")
    schedule.export_csv(tmp_path / "plan.csv")
    window.export_campaign_markdown_to(tmp_path / "campaign.md")
    window.export_campaign_html_to(tmp_path / "campaign.html")
    window.backup_workspace_to(tmp_path / "backup.zip")
    assert "BEGIN:VEVENT" in (tmp_path / "plan.ics").read_text(encoding="utf-8")
    assert "Approved:** v3 by `Ada`" in (tmp_path / "campaign.md").read_text(encoding="utf-8")

    drafts.select_draft(social.draft_id)
    drafts.body_input.setPlainText("scribble")  # unsaved edit; restore must ask before discarding
    window.answers["question"] = QMessageBox.Discard
    window.answers["Replace current workspace?"] = QMessageBox.Yes
    assert window.restore_workspace_from(tmp_path / "backup.zip")
    assert window.queue.get_draft(social.draft_id).status == "scheduled"
    QApplication.processEvents()
