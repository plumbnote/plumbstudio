"""Regressions found while filming the demo: clipped previews and misleading labels."""

from __future__ import annotations

from plumbstudio.generator import generate_drafts
from plumbstudio.models import Brief, preview_text

from test_mvp_hardening import BRIEF, window  # noqa: F401  (window is a fixture)

LONG = "Field teams: Capture site observations in one pocket notebook."


def test_preview_text_cuts_after_a_whole_word_and_marks_the_cut():
    assert preview_text("  short\n text ", 48) == "short text"
    cut = preview_text(LONG, 48)
    assert cut == "Field teams: Capture site observations in one…"
    assert len(cut) <= 48
    assert preview_text("x" * 60, 10) == "x" * 9 + "…"  # one long word: hard cut, still marked


def test_draft_list_and_schedule_rows_never_end_mid_word(window):  # noqa: F811
    queue = window.queue
    draft = generate_drafts(Brief.from_dict(dict(BRIEF)), ["Social"])[0]
    queue.enqueue([draft])
    queue.approve(draft.draft_id, "Ada")
    window.draft_view.refresh_queue_list()
    item_text = window.draft_view.draft_list.item(0).text()
    assert item_text.splitlines()[1] == preview_text(draft.latest_revision.body, 48)
    assert item_text.endswith("…")

    window.schedule_view.refresh()
    assert "…" in window.schedule_view.draft_selector.itemText(0)
    window.schedule_view.schedule_draft_id(draft.draft_id, "2099-01-11T09:00:00Z")
    window.schedule_view.refresh()
    assert window.schedule_view.table.item(0, 2).text().endswith(f"… ({draft.draft_id})")


def test_review_log_reads_as_past_events_and_empty_selector_is_not_misleading(window):  # noqa: F811
    queue = window.queue
    draft = generate_drafts(Brief.from_dict(dict(BRIEF)), ["Email"])[0]
    queue.enqueue([draft])
    queue.request_changes(draft.draft_id, "Ada", "Shorter")
    queue.approve(draft.draft_id, "Ada")
    window.draft_view.refresh_queue_list()
    window.draft_view.select_draft(draft.draft_id)
    assert window.draft_view.review_log.text().splitlines() == [
        "Ada · requested changes on v1: Shorter",
        "Ada · approved v1",
    ]

    window.schedule_view.schedule_draft_id(draft.draft_id, "2099-01-11T09:00:00Z")
    window.schedule_view.refresh()
    # Every approved draft is already scheduled: "no approved drafts yet" would be false.
    assert window.schedule_view.draft_selector.count() == 0
    assert window.schedule_view.draft_selector.placeholderText() == "No approved drafts waiting to be scheduled"
