"""Headless Qt 6 UI tests for PlumbStudio."""

from __future__ import annotations

import csv
import json
import os
import time
from datetime import datetime, timedelta, timezone

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")
from PySide6.QtCore import QDate, QDateTime, QEvent
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from plumbstudio import providers
from plumbstudio.queue import EditorialQueue
from plumbstudio.scheduler import LocalSchedulingAdapter
from plumbstudio.ui import app as app_module
from plumbstudio.ui.briefs import open_brief_store
from plumbstudio.ui.brief_workspace import BriefWorkspaceWidget
from plumbstudio.ui.draft_composer import DraftComposerWidget
from plumbstudio.ui.main_window import PlumbStudioMainWindow
from plumbstudio.ui.schedule_board import ScheduleBoardWidget
from plumbstudio.ui.theme import apply_theme, status_pill_colors


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


@pytest.fixture(autouse=True)
def discard_widgets(qapp):
    """Destroy each test's widgets so later restyles stay fast."""
    yield
    for widget in qapp.topLevelWidgets():
        widget.hide()
        widget.deleteLater()
    qapp.sendPostedEvents(None, QEvent.DeferredDelete)


@pytest.fixture(autouse=True)
def isolate_providers(monkeypatch, tmp_path):
    """Never read the developer's real providers.json or call a provider."""
    monkeypatch.setenv("PLUMBNOTE_HOME", str(tmp_path / "plumbnote-home"))


@pytest.fixture(autouse=True)
def dialogs(monkeypatch):
    """A modal dialog blocks forever offscreen: record and answer instead."""
    state = {"calls": [], "answer": None}

    def notify(kind):
        def handler(_parent, title, text, *args, **kwargs):
            state["calls"].append((kind, title, text))
            return QMessageBox.Ok

        return handler

    def question(_parent, title, text, *args, **kwargs):
        state["calls"].append(("question", title, text))
        assert state["answer"] is not None, f"Unexpected question: {title}: {text}"
        return state["answer"]

    def unexpected_file_dialog(*args, **kwargs):
        pytest.fail("unexpected file dialog")

    for kind in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, kind, notify(kind))
    monkeypatch.setattr(QMessageBox, "question", question)
    for name in ("getOpenFileName", "getSaveFileName", "getExistingDirectory"):
        monkeypatch.setattr(QFileDialog, name, unexpected_file_dialog)
    return state


@pytest.fixture
def workspace_paths(tmp_path):
    return tmp_path / "workspace.json", tmp_path / "schedules.json"


@pytest.fixture
def sample_brief_dict():
    return {
        "product": "Field Notes Kit",
        "benefit": "Capture site observations in one pocket notebook.",
        "cta": "Preview the field guide.",
        "audience": "Field teams",
        "product_facts": ["Pocket-sized", "Water-resistant cover"],
        "audience_notes": "Technicians who visit multiple sites daily.",
        "editorial_guidelines": "Keep language practical.",
        "brand": {
            "voice": "Practical and direct",
            "banned_terms": ["guarantee"],
            "channel_max_lengths": {"Email": 2000, "Social": 280},
        },
    }


@pytest.fixture
def generated(qapp, workspace_paths, sample_brief_dict):
    """A queue holding one Email and one Social draft."""
    queue = EditorialQueue(str(workspace_paths[0]))
    widget = BriefWorkspaceWidget(queue)
    widget.load_from_dict(sample_brief_dict)
    widget._on_generate()
    return queue


def _draft_id(queue, channel="Email"):
    return queue.list_drafts(channel=channel)[0].draft_id


def _composer(queue, channel="Email"):
    composer = DraftComposerWidget(queue)
    composer.select_draft(_draft_id(queue, channel))
    return composer


def _approved_board(queue, schedules, minutes=-5):
    draft_id = _draft_id(queue)
    queue.approve(draft_id, "reviewer")
    scheduler = LocalSchedulingAdapter(str(schedules))
    board = ScheduleBoardWidget(queue, scheduler)
    now = datetime.now(timezone.utc)
    schedule_id = board.schedule_draft_id(draft_id, (now + timedelta(hours=1)).isoformat())
    # Already-due items need the explicit opt-in; the board itself refuses past times.
    scheduler.reschedule(schedule_id, (now + timedelta(minutes=minutes)).isoformat(), allow_past=True, drafts=queue.drafts)
    board.refresh()
    return board, scheduler, draft_id, schedule_id


def _wait(qapp, condition, timeout=5.0):
    deadline = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        qapp.processEvents()
        time.sleep(0.01)


# -- theme and entrypoint ---------------------------------------------------


def test_theme_toggle(qapp):
    apply_theme(qapp, "dark")
    dark_sheet = qapp.styleSheet()
    apply_theme(qapp, "light")
    assert qapp.styleSheet() != dark_sheet
    dark, light = status_pill_colors("dark"), status_pill_colors("light")
    assert dark["pass_fg"] != light["pass_fg"]


def test_app_main_honours_workspace_argument(qapp, monkeypatch, tmp_path):
    opened = []
    monkeypatch.setattr(
        PlumbStudioMainWindow, "show", lambda self: opened.append(self.workspace_path)
    )
    monkeypatch.setattr(QApplication, "exec", lambda self: 0)
    target = tmp_path / "custom" / "workspace.json"
    assert app_module.main(["--workspace", str(target)]) == 0
    assert opened == [target]


def test_app_main_reports_corrupt_workspace(qapp, dialogs, tmp_path):
    broken = tmp_path / "workspace.json"
    broken.write_text("{not json", encoding="utf-8")
    assert app_module.main(["--workspace", str(broken)]) == 2
    assert dialogs["calls"][0][0] == "critical"


# -- brief and brand --------------------------------------------------------


def test_brief_workspace_generate(generated):
    assert {d.channel for d in generated.list_drafts()} == {"Email", "Social"}
    assert (generated.workspace_path.parent / ".plumbstudio" / "briefs.json").exists()


def test_generate_after_editing_a_loaded_brief_updates_it(qapp, workspace_paths, sample_brief_dict):
    queue = EditorialQueue(str(workspace_paths[0]))
    widget = BriefWorkspaceWidget(queue)
    widget.load_from_dict({**sample_brief_dict, "brief_id": "keepme01"})
    widget._on_generate()
    widget.product_facts_input.setPlainText("Pocket-sized\nShips in 2 days")
    widget._on_generate()
    briefs = open_brief_store(queue).load_briefs()
    assert [b.brief_id for b in briefs] == ["keepme01"]
    assert "Ships in 2 days" in briefs[0].product_facts


def test_default_layout_does_not_nest_brief_folder(tmp_path):
    queue = EditorialQueue(str(tmp_path / ".plumbstudio" / "workspace.json"))
    assert open_brief_store(queue).root == tmp_path / ".plumbstudio"


def test_brief_requires_fields(qapp, workspace_paths, dialogs):
    queue = EditorialQueue(str(workspace_paths[0]))
    BriefWorkspaceWidget(queue)._on_generate()
    assert queue.list_drafts() == []
    assert dialogs["calls"][0][1] == "Incomplete brief"


def test_brief_load_save_json(qapp, workspace_paths, sample_brief_dict, tmp_path):
    widget = BriefWorkspaceWidget(EditorialQueue(str(workspace_paths[0])))
    path = tmp_path / "brief.json"
    widget.load_from_dict(sample_brief_dict)
    widget.save_to_path(path)
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["product"] == sample_brief_dict["product"]
    assert saved["brand"]["banned_terms"] == ["guarantee"]
    widget.load_from_dict({"product": "Other"})
    assert widget.build_brief().brand.banned_terms == []


@pytest.mark.parametrize("payload", [[1, 2], {"brand": "loud"}, {"nope": 1}])
def test_brief_rejects_malformed_files(qapp, workspace_paths, payload):
    widget = BriefWorkspaceWidget(EditorialQueue(str(workspace_paths[0])))
    with pytest.raises((ValueError, TypeError)):
        widget.load_from_dict(payload)


def _providers_file(tmp_path):
    path = tmp_path / "providers.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "defaults": {"plumbstudio": "local-llm"},
                "providers": {
                    "other": {"type": "openai", "enabled": True},
                    "local-llm": {"type": "ollama", "enabled": True},
                },
            }
        ),
        encoding="utf-8",
    )
    return path


def test_ai_toggle_lists_providers(qapp, workspace_paths, tmp_path):
    widget = BriefWorkspaceWidget(
        EditorialQueue(str(workspace_paths[0])),
        providers_path=_providers_file(tmp_path),
    )
    assert widget.provider_combo.count() == 2
    assert widget.provider_combo.currentData() == "local-llm"
    assert not widget.provider_combo.isEnabled()
    widget.ai_toggle.setChecked(True)
    assert widget.provider_combo.isEnabled()


@pytest.mark.parametrize("succeeds", [True, False])
def test_ai_generation_and_template_fallback(
    qapp, workspace_paths, sample_brief_dict, tmp_path, monkeypatch, succeeds, dialogs
):
    dialogs["answer"] = QMessageBox.Yes  # consent to send the brief
    def fake(brief, channel, **kwargs):
        assert kwargs["provider"] == "local-llm"
        if succeeds:
            return f"AI {channel} copy", None
        raise TypeError("unexpected provider payload")

    monkeypatch.setattr(providers, "generate_channel_copy_ai", fake)
    queue = EditorialQueue(str(workspace_paths[0]))
    widget = BriefWorkspaceWidget(queue, providers_path=_providers_file(tmp_path))
    widget.load_from_dict(sample_brief_dict)
    widget.ai_toggle.setChecked(True)
    widget._on_generate()
    _wait(qapp, lambda: not widget.is_generating)

    authors = {d.revisions[0].author for d in queue.list_drafts()}
    assert authors == ({"ai:local-llm"} if succeeds else {"generator"})
    assert ("local template" in widget.last_notice) is not succeeds
    assert widget.generate_btn.isEnabled()


def test_ai_generation_needs_consent_before_anything_is_sent(
    qapp, workspace_paths, sample_brief_dict, tmp_path, monkeypatch, dialogs
):
    sent = []
    monkeypatch.setattr(
        providers, "generate_channel_copy_ai", lambda brief, channel, **kw: sent.append(channel) or ("AI copy", None)
    )
    queue = EditorialQueue(str(workspace_paths[0]))
    widget = BriefWorkspaceWidget(queue, providers_path=_providers_file(tmp_path))
    widget.load_from_dict(sample_brief_dict)
    widget.ai_toggle.setChecked(True)

    dialogs["answer"] = QMessageBox.No
    widget._on_generate()
    assert not widget.is_generating and sent == [] and queue.list_drafts() == []
    kind, title, text = dialogs["calls"][-1]
    assert kind == "question" and "Send brief" in title and "127.0.0.1" in text

    dialogs["answer"] = QMessageBox.Yes
    widget._on_generate()
    _wait(qapp, lambda: not widget.is_generating)
    assert sent and len(queue.list_drafts()) == len(sent)
    asked = len(dialogs["calls"])
    widget._on_generate()  # same provider, same session: not asked again
    _wait(qapp, lambda: not widget.is_generating)
    assert len(dialogs["calls"]) == asked


def test_ai_without_providers_falls_back(qapp, workspace_paths, sample_brief_dict):
    queue = EditorialQueue(str(workspace_paths[0]))
    widget = BriefWorkspaceWidget(queue)
    widget.load_from_dict(sample_brief_dict)
    widget.ai_toggle.setChecked(True)
    widget._on_generate()
    assert len(queue.list_drafts()) == 2
    assert "local template" in widget.last_notice


# -- draft composer ---------------------------------------------------------


def test_draft_composer_revise_diff_approve(generated, dialogs):
    dialogs["answer"] = QMessageBox.Yes
    composer = _composer(generated)
    draft_id = composer.current_draft_id()
    assert composer.compliance_list.item(0).text().startswith(("PASS", "FAIL"))
    assert not composer.save_revision_btn.isEnabled()

    composer.body_input.setPlainText(composer.body_input.toPlainText() + " Extra.")
    assert composer.save_revision_btn.isEnabled()
    assert not composer.approve_btn.isEnabled()
    composer.author_input.setText("copywriter")
    composer.note_input.setText("Tightened messaging")
    composer._save_revision()

    assert len(generated.get_draft(draft_id).revisions) == 2
    assert "+" in composer.current_diff_text()
    assert composer.note_input.text() == ""

    composer._approve()
    draft = generated.get_draft(draft_id)
    assert draft.status == "approved"
    assert draft.approved_by == "copywriter"
    assert not composer.approve_btn.isEnabled()


def test_generator_is_never_recorded_as_reviewer(generated, dialogs):
    dialogs["answer"] = QMessageBox.Yes
    composer = _composer(generated)
    composer._approve()
    assert generated.get_draft(composer.current_draft_id()).approved_by == "reviewer"


def test_subject_only_change_shows_in_diff(generated):
    composer = _composer(generated)
    composer.subject_input.setText("A new subject")
    composer._save_revision()
    assert "+Subject: A new subject" in composer.current_diff_text()


def test_revision_checks_use_the_stored_brief(generated, dialogs):
    composer = _composer(generated)
    draft_id = composer.current_draft_id()
    composer.body_input.setPlainText("We guarantee results.")
    live = [
        composer.compliance_list.item(i).text()
        for i in range(composer.compliance_list.count())
    ]
    assert any(text.startswith("FAIL · banned terms") for text in live)
    composer._save_revision()
    saved = EditorialQueue(str(generated.workspace_path)).get_draft(draft_id)
    failed = {c.rule for c in saved.latest_revision.checks if not c.passed}
    assert {"banned_terms", "required_cta", "required_product"} <= failed

    dialogs["answer"] = QMessageBox.No
    composer._approve()
    assert generated.get_draft(draft_id).status == "awaiting_review"


def test_unsaved_edits_survive_cancel_and_filtering(qapp, generated, dialogs):
    composer = _composer(generated)
    email_id = composer.current_draft_id()
    composer.body_input.setPlainText("Unsaved words")

    composer.status_filter.setCurrentIndex(composer.status_filter.findData("approved"))
    assert composer.body_input.toPlainText() == "Unsaved words"
    composer.status_filter.setCurrentIndex(0)

    dialogs["answer"] = QMessageBox.Cancel
    composer.select_draft(_draft_id(generated, "Social"))
    qapp.processEvents()
    assert composer.current_draft_id() == email_id
    assert composer.body_input.toPlainText() == "Unsaved words"
    assert composer.draft_list.currentItem() is not None

    dialogs["answer"] = QMessageBox.Discard
    composer.select_draft(_draft_id(generated, "Social"))
    assert composer.current_draft_id() == _draft_id(generated, "Social")
    assert not composer.is_dirty()


def test_approve_while_filtered_clears_editor(generated, dialogs):
    dialogs["answer"] = QMessageBox.Yes
    composer = _composer(generated)
    composer.status_filter.setCurrentIndex(
        composer.status_filter.findData("awaiting_review")
    )
    updated = []
    composer.draft_updated.connect(updated.append)
    draft_id = composer.current_draft_id()
    composer._approve()
    assert updated == [draft_id]
    assert composer.current_draft_id() is None
    assert composer.body_input.toPlainText() == ""
    assert not composer.approve_btn.isEnabled()


def test_draft_request_changes(generated, dialogs):
    composer = _composer(generated)
    draft_id = composer.current_draft_id()
    composer._request_changes()
    assert generated.get_draft(draft_id).status == "awaiting_review"
    assert dialogs["calls"][-1][1] == "Request changes"

    composer.note_input.setText("Add stronger CTA")
    composer._request_changes()
    draft = generated.get_draft(draft_id)
    assert draft.status == "changes_requested"
    assert draft.review_notes[-1].note == "Add stronger CTA"


def test_channels_side_by_side(qapp, generated):
    composer = _composer(generated)
    assert composer.compare_layout.count() == 2
    composer._open_sibling(_draft_id(generated, "Social"))
    qapp.processEvents()
    assert composer.current_draft_id() == _draft_id(generated, "Social")


# -- schedule board ---------------------------------------------------------


def test_schedule_deliver_export(generated, workspace_paths, tmp_path):
    board, scheduler, draft_id, schedule_id = _approved_board(
        generated, workspace_paths[1]
    )
    assert scheduler.schedules[schedule_id].status == "scheduled"
    board._run_due()
    assert scheduler.schedules[schedule_id].status == "delivered"
    assert generated.get_draft(draft_id).status == "delivered"

    json_path = tmp_path / "out.json"
    csv_path = tmp_path / "out.csv"
    board.export_json(json_path)
    board.export_csv(csv_path)
    assert json.loads(json_path.read_text(encoding="utf-8"))["schedules"]
    with csv_path.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert rows[0]["status"] == "delivered" and rows[0]["receipt"]


def test_mark_delivered_needs_a_pending_selection(generated, workspace_paths):
    board, scheduler, _draft, schedule_id = _approved_board(
        generated, workspace_paths[1], minutes=60
    )
    assert not board.mark_delivered_btn.isEnabled()
    board._mark_delivered()
    assert scheduler.schedules[schedule_id].status == "scheduled"
    board.table.selectRow(0)
    assert board.mark_delivered_btn.isEnabled()
    board._mark_delivered()
    assert scheduler.schedules[schedule_id].status == "delivered"
    assert not board.mark_delivered_btn.isEnabled()


@pytest.mark.parametrize("action", ["revise", "request_changes"])
def test_superseded_revision_is_not_delivered(generated, workspace_paths, action):
    board, scheduler, draft_id, schedule_id = _approved_board(
        generated, workspace_paths[1]
    )
    if action == "revise":
        generated.revise(draft_id, "Rewritten", "editor")
    else:
        generated.request_changes(draft_id, "reviewer", "Stop this one")
    board._run_due()
    record = scheduler.schedules[schedule_id]
    assert record.status == "failed" and record.error


def test_schedule_time_is_utc(generated, workspace_paths):
    board = ScheduleBoardWidget(
        generated, LocalSchedulingAdapter(str(workspace_paths[1]))
    )
    epoch = int(datetime(2030, 3, 31, 2, 30, tzinfo=timezone.utc).timestamp())
    board.schedule_datetime.setDateTime(QDateTime.fromSecsSinceEpoch(epoch))
    assert board.scheduled_for_iso() == "2030-03-31T02:30:00Z"
    assert board.schedule_datetime.text() == "2030-03-31 02:30 UTC"


def test_calendar_day_filters_table(generated, workspace_paths):
    board, *_ = _approved_board(generated, workspace_paths[1])
    board.filter_by_day(QDate(2000, 1, 1))
    assert board.table.rowCount() == 0
    board.filter_by_day(None)
    assert board.table.rowCount() == 1


# -- main window ------------------------------------------------------------


def test_main_window_views_and_navigation(
    qapp, workspace_paths, sample_brief_dict, dialogs
):
    window = PlumbStudioMainWindow(workspace_path=str(workspace_paths[0]))
    assert window.stack.count() == 4
    assert not window.nav_list.item(0).icon().isNull()

    window.brief_view.load_from_dict(sample_brief_dict)
    window.brief_view._on_generate()
    assert window.stack.currentIndex() == 1
    assert window.draft_view.draft_list.count() == 2
    assert "Enqueued 2" in window.statusBar().currentMessage()

    window.nav_list.setCurrentRow(2)
    assert window.stack.currentIndex() == 2
    window.apply_theme_mode("light")
    assert window.theme_mode == "light"
    window.apply_theme_mode("dark")
    assert window.theme_mode == "dark"
    assert dialogs["calls"] == []


def test_main_window_workspace_switch(
    qapp, workspace_paths, sample_brief_dict, tmp_path
):
    workspace = workspace_paths[0]
    window = PlumbStudioMainWindow(workspace_path=str(workspace))
    window.brief_view.load_from_dict(sample_brief_dict)
    window.brief_view._on_generate()

    window.set_workspace_path(tmp_path / "alt" / "workspace.json")
    assert window.queue.list_drafts() == []
    assert window.draft_view.draft_list.count() == 0
    window.set_workspace_path(workspace)
    assert len(window.queue.list_drafts()) == 2
    assert window.brief_view.voice_input.text() == "Practical and direct"


@pytest.mark.parametrize("content", ['{"product": "a brief"}', "[]", "{broken"])
def test_opening_a_non_workspace_file_leaves_it_untouched(
    qapp, workspace_paths, tmp_path, dialogs, content
):
    window = PlumbStudioMainWindow(workspace_path=str(workspace_paths[0]))
    other = tmp_path / "brief.json"
    other.write_text(content, encoding="utf-8")
    assert window.open_workspace(other) is False
    assert other.read_text(encoding="utf-8") == content
    assert window.workspace_path == workspace_paths[0]
    assert dialogs["calls"][-1][0] == "warning"
