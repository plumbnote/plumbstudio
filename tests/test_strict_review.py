"""Regressions for the strict review (PST-xx IDs in the test names)."""

from __future__ import annotations

import argparse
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


# -- PST-11: default workspace does not depend on the launch folder --------------


def test_pst11_default_workspace_is_per_user_unless_a_legacy_one_exists(tmp_path, monkeypatch):
    from pathlib import Path

    from plumbstudio.queue import default_workspace_path

    home, cwd = tmp_path / "home", tmp_path / "somewhere"
    cwd.mkdir()
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    monkeypatch.chdir(cwd)
    assert default_workspace_path() == (home / ".plumbstudio" / "workspace.json", None)
    legacy = cwd / ".plumbstudio" / "workspace.json"
    legacy.parent.mkdir()
    legacy.write_text('{"drafts": {}}', encoding="utf-8")
    path, notice = default_workspace_path()
    assert path.resolve() == legacy.resolve() and "current folder" in notice


# -- PST-12 / SU-02: shared settings ----------------------------------------------


def test_pst12_settings_follow_plumbnote_home_and_merge(tmp_path, monkeypatch):
    from plumbstudio.settings_sync import default_settings_path, save_shared_theme

    monkeypatch.setenv("PLUMBNOTE_HOME", str(tmp_path))
    assert default_settings_path() == tmp_path / "settings.json"
    (tmp_path / "settings.json").write_text('{"workspace_root": "C:/w", "theme": "dark"}', encoding="utf-8")
    save_shared_theme("light")
    assert json.loads((tmp_path / "settings.json").read_text(encoding="utf-8")) == {
        "workspace_root": "C:/w", "theme": "light", "version": 1
    }


def test_pst12_unreadable_settings_are_never_overwritten(tmp_path):
    from plumbstudio.settings_sync import load_shared_theme, save_shared_theme

    target = tmp_path / "settings.json"
    target.write_bytes(b'{"workspace_root": "C:/w", \xff')
    assert load_shared_theme(target) is None
    with pytest.raises(ValueError, match="Could not read"):
        save_shared_theme("light", target)
    assert target.read_bytes() == b'{"workspace_root": "C:/w", \xff'


# -- PST-13: brief types are checked at the boundary -------------------------------


@pytest.mark.parametrize(
    "payload, message",
    [
        ([1, 2], "must be a JSON object"),
        ({**BRIEF, "product": 123}, "'product' must be text"),
        ({**BRIEF, "product_facts": "Waterproof"}, "'product_facts' must be a list of text"),
        ({**BRIEF, "brand": {"banned_terms": "xyz"}}, "'banned_terms' must be a list of text"),
        ({**BRIEF, "brand": {"channel_max_lengths": {"Social": "280"}}}, "positive whole number"),
        ({**BRIEF, "prodcut": "typo"}, "unknown field"),
    ],
)
def test_pst13_bad_brief_types_are_clean_cli_errors(tmp_path, capsys, payload, message):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    assert _cli(tmp_path, "generate", str(path)) == 2
    assert message in capsys.readouterr().err
    assert not (tmp_path / "workspace.json").exists()


# -- PST-14 / PST-36: guideline checks ---------------------------------------------


def test_pst14_banned_terms_match_whole_words_in_subject_and_body():
    from plumbstudio.generator import run_guideline_checks
    from plumbstudio.models import BrandGuidelines

    brief = Brief.from_dict({**BRIEF})
    brief.brand = BrandGuidelines(banned_terms=["free", "ass"])

    def banned(body, subject=None):
        return next(c for c in run_guideline_checks(brief, "Email", body, subject) if c.rule == "banned_terms")

    assert banned("our classic class").passed
    assert not banned("Go", subject="FREE offer").passed
    assert "free" in banned("Totally free.").detail


def test_pst36_spelled_out_figures_need_the_brief():
    from plumbstudio.generator import find_unsupported_claims

    brief = Brief.from_dict({**BRIEF})
    assert find_unsupported_claims(brief, "Beats rivals by fifty percent") == ["fifty percent"]
    assert find_unsupported_claims(brief, "It cuts costs in half") == ["in half"]
    assert find_unsupported_claims(brief, "Double-check the order") == []


# -- PST-16 / PST-19 / PST-20 / SU-12: AI provider boundary (mocked, never a real call) --


def _provider_config(tmp_path, secret="keyring", provider_id="groq"):
    path = tmp_path / "providers.json"
    path.write_text(json.dumps({
        "version": 1,
        "providers": {provider_id: {"enabled": True, "type": "groq", "secret": secret}},
        "defaults": {"plumbstudio": provider_id},
    }), encoding="utf-8")
    return path


class _Reply:
    def __init__(self, raw: bytes):
        self.raw = raw

    def read(self, _limit=-1):
        return self.raw

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


def _generate_with(monkeypatch, tmp_path, urlopen, key="sk-secret-sentinel"):
    import sys

    from plumbstudio import providers
    from plumbstudio.generator import _generate_channel_copy

    class Keyring:
        @staticmethod
        def get_password(_service, _name):
            return key

    monkeypatch.setitem(sys.modules, "keyring", Keyring)
    monkeypatch.setattr(providers, "_urlopen", urlopen)
    failures = {}
    brief = Brief.from_dict({**BRIEF})
    copy = providers.generate_channel_copy_ai(brief, "Email", path=str(_provider_config(tmp_path)), failures=failures)
    return copy, failures, _generate_channel_copy(brief, "Email")


def test_pst16_http_failure_reason_is_reported_without_the_key(tmp_path, monkeypatch):
    import io
    import urllib.error

    def refuse(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 401, "unauthorized", None, io.BytesIO(b"sk-secret-sentinel"))

    copy, failures, template = _generate_with(monkeypatch, tmp_path, refuse)
    assert copy == template
    assert failures == {"Email": "groq answered HTTP 401"}


def test_pst16_a_non_json_page_is_never_used_as_copy(tmp_path, monkeypatch):
    portal = b"<html><body>Please sign in to the hotel wifi</body></html>"
    copy, failures, template = _generate_with(monkeypatch, tmp_path, lambda request, timeout: _Reply(portal))
    assert copy == template and "no usable reply" in failures["Email"]


def test_pst16_plain_text_model_reply_is_refused(tmp_path, monkeypatch):
    reply = json.dumps({"choices": [{"message": {"content": "Just some prose, not JSON"}}]}).encode()
    copy, failures, template = _generate_with(monkeypatch, tmp_path, lambda request, timeout: _Reply(reply))
    assert copy == template and "no JSON object with a body" in failures["Email"]


def test_pst16_missing_key_is_named(tmp_path, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    _copy, failures, _template = _generate_with(monkeypatch, tmp_path, None, key=None)
    assert "no API key found for groq" in failures["Email"]


@pytest.mark.parametrize(
    "new_url",
    ["http://api.example.com/v1/x", "https://api.example.com:8443/v1/x", "https://evil.example.net/v1/x"],
)
def test_pst19_redirects_must_keep_scheme_host_and_port(new_url):
    import urllib.error
    import urllib.request

    from plumbstudio.providers import _SameHostRedirectHandler

    request = urllib.request.Request("https://api.example.com/v1/chat", data=b"{}", headers={"Authorization": "Bearer k"})
    with pytest.raises(urllib.error.URLError, match="another origin"):
        _SameHostRedirectHandler().redirect_request(request, None, 302, "Found", {}, new_url)
    same = _SameHostRedirectHandler().redirect_request(request, None, 302, "Found", {}, "https://api.example.com/v2/chat")
    assert same.full_url == "https://api.example.com/v2/chat"


def test_pst20_dpapi_ids_use_plumbcenter_file_names_and_cannot_traverse(tmp_path, monkeypatch):
    from plumbstudio.providers import _read_dpapi_file

    home = tmp_path / "home"
    monkeypatch.setenv("PLUMBNOTE_HOME", str(home))
    config = home / "providers.json"
    (home / "secrets").mkdir(parents=True)
    (home / "secrets" / "my_llm.dpapi").write_bytes(b"blob")
    (tmp_path / "outside.dpapi").write_bytes(b"secret elsewhere")
    assert _read_dpapi_file("my llm", config) == b"blob"
    assert _read_dpapi_file("../outside", config) is None
    assert _read_dpapi_file("openai", config) is None


def test_the_contract_bin_file_wins_over_a_leftover_dpapi_file(tmp_path, monkeypatch):
    import sys

    from plumbstudio import providers

    monkeypatch.setenv("PLUMBNOTE_HOME", str(tmp_path))
    monkeypatch.setitem(sys.modules, "keyring", None)
    (tmp_path / "secrets").mkdir()
    (tmp_path / "secrets" / "groq.dpapi").write_bytes(b"old")
    (tmp_path / "secrets" / "groq.bin").write_bytes(b"new")
    monkeypatch.setattr(providers, "_unprotect_dpapi", lambda blob: {b"old": "old-key", b"new": "new-key"}[blob])
    config = _provider_config(tmp_path, secret="dpapi")
    provider = providers.get_provider("groq", str(config))
    assert providers._resolve_api_key(provider, config) == "new-key"
    (tmp_path / "secrets" / "groq.bin").unlink()  # legacy file still works on its own
    assert providers._resolve_api_key(provider, config) == "old-key"


def test_su12_a_dpapi_file_is_found_even_when_providers_json_says_keyring(tmp_path, monkeypatch):
    import sys

    from plumbstudio import providers

    monkeypatch.setenv("PLUMBNOTE_HOME", str(tmp_path))
    monkeypatch.setitem(sys.modules, "keyring", None)  # no keyring available
    (tmp_path / "secrets").mkdir()
    (tmp_path / "secrets" / "groq.dpapi").write_bytes(b"blob")
    monkeypatch.setattr(providers, "_unprotect_dpapi", lambda blob: "dpapi-key" if blob == b"blob" else None)
    config = _provider_config(tmp_path, secret="keyring")
    provider = providers.get_provider("groq", str(config))
    assert providers._resolve_api_key(provider, config) == "dpapi-key"


def test_pst17_a_save_never_overwrites_changes_made_by_another_program(tmp_path):
    queue, scheduler = _scheduled(tmp_path)[:2]
    other_queue, other_scheduler = open_workspace(tmp_path / "workspace.json")
    draft_id = next(iter(other_queue.drafts))
    other_queue.revise(draft_id, "Edited in another window", "editor")
    with pytest.raises(ValueError, match="changed by another program"):
        queue.save()
    with pytest.raises(ValueError, match="changed by another program"):
        scheduler.save()
    queue.load()
    scheduler.load()
    queue.save()  # after a reload the save goes through
    assert queue.drafts[draft_id].latest_revision.body == "Edited in another window"


# -- review of the fixes: a stale file is refused before anything is written --------


def _other_program_edits(tmp_path, name):
    """Simulate a second program saving ``name`` (workspace.json or schedules.json)."""
    path = tmp_path / name
    path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")


def test_f2_revise_with_a_stale_schedule_file_changes_nothing_and_retries_once(tmp_path):
    from plumbstudio._io import StaleFileError

    queue, scheduler, draft, record = _scheduled(tmp_path)
    schedule_file = scheduler.workspace_path
    _other_program_edits(tmp_path, schedule_file.name)
    before = (tmp_path / "workspace.json").read_bytes()
    with pytest.raises(StaleFileError, match="changed by another program"):
        queue.revise(draft.draft_id, UNAPPROVED, "editor")
    assert len(draft.revisions) == 1 and draft.status == "scheduled"
    assert (tmp_path / "workspace.json").read_bytes() == before
    queue.load()
    scheduler.load()
    queue.revise(draft.draft_id, UNAPPROVED, "editor")  # the retry
    assert len(queue.drafts[draft.draft_id].revisions) == 2
    assert scheduler.schedules[record.schedule_id].status == "failed"


def test_f3_mark_posted_with_a_stale_workspace_leaves_both_files_alone(tmp_path):
    from plumbstudio._io import StaleFileError
    from plumbstudio.cli import cmd_deliver

    queue, scheduler, draft, record = _scheduled(tmp_path)
    _other_program_edits(tmp_path, "workspace.json")
    before = scheduler.workspace_path.read_bytes()
    args = argparse.Namespace(schedule_id=record.schedule_id, all_due=False, as_of=None)
    with pytest.raises(StaleFileError):
        cmd_deliver(args, queue, scheduler)
    # Not recorded as posted in the schedule file, so it cannot disagree with the draft.
    assert scheduler.workspace_path.read_bytes() == before
    assert record.status == "scheduled" and draft.status == "scheduled"


def test_f3_schedule_with_a_stale_workspace_writes_no_schedule(tmp_path):
    from plumbstudio._io import StaleFileError
    from plumbstudio.cli import cmd_schedule

    queue, scheduler = open_workspace(str(tmp_path / "workspace.json"))
    draft = generate_drafts(Brief.from_dict(dict(BRIEF)), ["Email"])[0]
    queue.enqueue([draft])
    queue.approve(draft.draft_id, "lead")
    _other_program_edits(tmp_path, "workspace.json")
    args = argparse.Namespace(draft_id=draft.draft_id, at=FUTURE, allow_past=False)
    with pytest.raises(StaleFileError):
        cmd_schedule(args, queue, scheduler)
    assert not scheduler.workspace_path.exists() and draft.status == "approved"


def test_f4_generated_drafts_survive_a_workspace_changed_meanwhile(window):
    queue = window.queue
    old = generate_drafts(Brief.from_dict(dict(BRIEF)), ["Email"])[0]
    queue.enqueue([old])
    other_queue, _ = open_workspace(str(queue.workspace_path))
    other_queue.approve(old.draft_id, "other-window")  # another program saves first
    new = generate_drafts(Brief.from_dict(dict(BRIEF)), ["Social"])[0]
    window.brief_view._finish({"brief": Brief.from_dict(dict(BRIEF)), "queue": queue, "ai": False, "drafts": [new]})
    on_disk = open_workspace(str(queue.workspace_path))[0].drafts
    assert new.draft_id in on_disk and on_disk[old.draft_id].status == "approved"


def test_f8_bulk_schedule_reports_a_stale_file_instead_of_skipping(window):
    from plumbstudio._io import StaleFileError

    queue, scheduler = window.queue, window.scheduler
    draft = generate_drafts(Brief.from_dict(dict(BRIEF)), ["Email"])[0]
    queue.enqueue([draft])
    queue.approve(draft.draft_id, "lead")
    _other_program_edits(queue.workspace_path.parent, "workspace.json")
    with pytest.raises(StaleFileError):
        window.draft_view.bulk_reschedule([draft.draft_id], when="2099-03-01T09:00:00Z")
    assert window.draft_view.bulk_skipped == 0 and not scheduler.list_schedules()


@pytest.mark.parametrize("name", ["Workspace.JSON", "SCHEDULES.json", "Campaign.Schedules.JSON"])
def test_f9_data_file_names_are_matched_without_regard_to_case(tmp_path, name):
    from plumbstudio._io import refuse_data_file

    (tmp_path / "workspace.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="Refusing to export"):
        refuse_data_file(tmp_path / name)


def test_exit_code_2_for_not_found_and_missing_argument(tmp_path, capsys):
    assert _cli(tmp_path, "inspect", "nope") == 2
    assert _cli(tmp_path, "schedule", "nope", "--at", FUTURE) == 2
    assert _cli(tmp_path, "mark-posted") == 2


def test_exit_code_3_when_the_gui_extra_is_missing(tmp_path, monkeypatch, capsys):
    import builtins

    real = builtins.__import__

    def fake(name, *a, **k):
        if name.startswith("PySide6") or name.endswith("ui.app") or name == "ui.app":
            raise ImportError("blocked", name="PySide6")
        return real(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", fake)
    assert _cli(tmp_path, "gui") == 3  # a missing dependency
    err = capsys.readouterr().err.strip().splitlines()
    assert len(err) == 1 and err[0].startswith("plumbstudio: error:") and "plumbstudio[gui]" in err[0]


# -- overnight pass 1: hostile audit of the fixes -----------------------------------


def test_export_after_changes_requested_says_the_approval_no_longer_holds(tmp_path):
    queue, _scheduler, draft, _record = _scheduled(tmp_path)
    queue.request_changes(draft.draft_id, "lead", "Not yet")
    warning = "Not approved (changes requested): do not post this copy."
    assert warning in export_campaign_markdown(queue.list_drafts())
    assert warning in export_campaign_html(queue.list_drafts())


def test_reviving_a_schedule_after_reapproval_makes_the_draft_scheduled_again(tmp_path):
    queue, scheduler, draft, record = _scheduled(tmp_path)
    queue.request_changes(draft.draft_id, "lead", "Not yet")
    assert record.status == "failed"
    queue.approve(draft.draft_id, "lead")
    scheduler.reschedule(record.schedule_id, "2099-02-01T09:00:00Z", drafts=queue.drafts)
    assert record.status == "scheduled" and draft.status == "scheduled"
    with pytest.raises(ValueError, match="already scheduled"):
        queue.approve(draft.draft_id, "lead")


def test_shared_settings_expand_a_tilde_home_and_keep_the_plumbcenter_version_key(tmp_path, monkeypatch):
    from plumbstudio.settings_sync import default_settings_path, save_shared_theme

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("PLUMBNOTE_HOME", "~/pn")
    assert default_settings_path() == tmp_path / "pn" / "settings.json"
    save_shared_theme("dark")
    assert json.loads(default_settings_path().read_text(encoding="utf-8")) == {"version": 1, "theme": "dark"}


def test_undo_of_a_bulk_step_never_drops_later_work(window):
    queue = window.queue
    draft = generate_drafts(Brief.from_dict(dict(BRIEF)), ["Email"])[0]
    queue.enqueue([draft])
    assert window.draft_view.bulk_approve([draft.draft_id], reviewer="lead") == 1
    queue.revise(draft.draft_id, "Later edit, made after the bulk approve", "editor")
    count = window.undo_stack.count()
    window.undo()
    assert window.undo_stack.count() == count - 1  # the stale step is gone, not applied
    assert queue.drafts[draft.draft_id].latest_revision.body == "Later edit, made after the bulk approve"
    # With nothing in between, undo still works.
    other = generate_drafts(Brief.from_dict(dict(BRIEF)), ["Social"])[0]
    queue.enqueue([other])
    window.draft_view.bulk_approve([other.draft_id], reviewer="lead")
    window.undo()
    assert queue.drafts[other.draft_id].status == "awaiting_review"
