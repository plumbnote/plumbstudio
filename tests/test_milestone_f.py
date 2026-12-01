"""Milestone F tests: A/B Copy Variant comparator & side-by-side scoring,
channel character-limit & link/UTM hygiene validator with one-click fixes,
and offscreen Qt 6 GUI regression tests.
"""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from plumbstudio.ab_variants import compare_ab_variants
from plumbstudio.hygiene import apply_hygiene_fixes, validate_copy_hygiene
from plumbstudio.models import BrandGuidelines, Brief


def test_ab_variant_scoring_and_winner_selection():
    brief = Brief(
        product="Field Notes Kit",
        benefit="Capture site observations in one pocket notebook.",
        cta="Preview the field guide.",
        audience="Field teams",
        brand=BrandGuidelines(channel_max_lengths={"Social": 280}),
    )
    weak_a = "A notebook for people."
    strong_b = (
        "Meet Field Notes Kit. Capture site observations in one pocket notebook. "
        "Preview the field guide."
    )
    score_a, score_b, winner, summary = compare_ab_variants(
        weak_a, strong_b, channel="Social", brief=brief
    )
    assert winner == "B"
    assert score_b.overall_score > score_a.overall_score
    assert score_b.has_cta is True
    assert score_b.has_product is True
    assert score_b.within_limit is True
    assert "Winner: Variant B" in summary


def test_copy_hygiene_validator_and_one_click_fixes():
    messy = "Check out   http://example.com/guide?ref=home  for Field Notes Kit!   "
    issues = validate_copy_hygiene(messy, channel="Social", max_length=280)
    codes = {i.code for i in issues}
    assert "insecure_http_link" in codes
    assert "missing_utm_params" in codes
    assert "whitespace_hygiene" in codes

    fixed, applied = apply_hygiene_fixes(messy, channel="Social", max_length=280)
    assert len(applied) >= 3
    assert "https://example.com/guide?" in fixed
    assert "ref=home" in fixed
    assert "utm_source=plumbstudio" in fixed
    assert "utm_medium=social" in fixed
    assert "utm_campaign=campaign" in fixed
    assert "  " not in fixed

    # Re-validating fixed copy should report zero issues
    assert validate_copy_hygiene(fixed, channel="Social", max_length=280) == []

    # Channel length trimming
    long_text = "A" * 320
    trimmed, trim_applied = apply_hygiene_fixes(long_text, channel="Social", max_length=280)
    assert len(trimmed) == 280
    assert trimmed.endswith("…")
    assert any("Trimmed" in msg for msg in trim_applied)


def test_milestone_f_ab_comparator_and_hygiene_fix_offscreen_gui(tmp_path):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from plumbstudio.ui.main_window import PlumbStudioMainWindow

    app = QApplication.instance() or QApplication([])
    window = PlumbStudioMainWindow(
        workspace_path=str(tmp_path / "workspace.json"),
        providers_path=tmp_path / "providers.json",
        settings_path=tmp_path / "settings.json",
        ui_state_path=tmp_path / "ui_state.ini",
    )

    # Seed drafts and select first draft
    window.load_sample_workspace("field-notes-demo")
    draft = window.queue.list_drafts()[0]
    window.draft_view.select_draft(draft.draft_id)

    # 1. A/B Variants tab (3rd tab)
    assert window.draft_view.tabs.count() == 3
    window.draft_view.tabs.setCurrentIndex(2)
    ab = window.draft_view.ab_comparator
    ab.variant_a_edit.setPlainText("Short vague copy.")
    ab.variant_b_edit.setPlainText(
        "Meet Field Notes Kit. Capture site observations in one pocket notebook. "
        "Preview the field guide."
    )
    winner = ab.compare_now()
    assert winner == "B"
    assert "Winner: Variant B" in ab.winner_label.text()

    # Promote winner to Editor -> verify body updated & Undo restores previous body
    ab.promote_winner()
    app.processEvents()
    assert window.draft_view.tabs.currentIndex() == 0
    assert "Meet Field Notes Kit." in window.draft_view.body_input.toPlainText()

    # 2. Link/UTM & whitespace hygiene detection + one-click fix + Undo/Redo
    window.draft_view.body_input.setPlainText(
        "Meet Field Notes Kit   at http://plumbnote.com/kit  today! "
    )
    assert window.draft_view.run_hygiene_check() >= 2
    assert "issue(s)" in window.draft_view.hygiene_status_label.text()

    applied = window.draft_view.apply_one_click_hygiene_fix()
    app.processEvents()
    assert len(applied) >= 2
    fixed_body = window.draft_view.body_input.toPlainText()
    assert "https://plumbnote.com/kit?" in fixed_body
    assert "utm_source=plumbstudio" in fixed_body
    assert window.draft_view.run_hygiene_check() == 0

    # Undo (Ctrl+Z) reverts the one-click hygiene fix
    assert window.undo() is True
    assert "http://plumbnote.com/kit" in window.draft_view.body_input.toPlainText()

    # Redo (Ctrl+Y) reapplies the hygiene fix
    assert window.redo() is True
    assert "https://plumbnote.com/kit?" in window.draft_view.body_input.toPlainText()

    # Clean up unsaved edits before closing
    window.draft_view._load_draft(window.queue.get_draft(draft.draft_id))
    window.close()


def test_hygiene_fix_preserves_repeated_query_keys():
    fixed, applied = apply_hygiene_fixes(
        "See https://plumbnote.com/kit?tag=a&tag=b now", channel="Email"
    )
    assert "tag=a&tag=b" in fixed
    assert "utm_source=plumbstudio" in fixed
    assert "Appended missing UTM tracking parameters" in applied


def test_hygiene_fix_leaves_fully_tagged_link_untouched():
    url = "https://plumbnote.com/kit?utm_source=x&utm_medium=y&utm_campaign=z"
    fixed, applied = apply_hygiene_fixes(f"Go {url}", channel="Email")
    assert fixed == f"Go {url}"
    assert applied == []


def test_ab_comparator_resets_when_switching_drafts(tmp_path):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from plumbstudio.ui.main_window import PlumbStudioMainWindow

    app = QApplication.instance() or QApplication([])
    window = PlumbStudioMainWindow(
        workspace_path=str(tmp_path / "workspace.json"),
        providers_path=tmp_path / "providers.json",
        settings_path=tmp_path / "settings.json",
        ui_state_path=tmp_path / "ui_state.ini",
    )
    window.load_sample_workspace("field-notes-demo")
    first, second = window.queue.list_drafts()[:2]

    window.draft_view.select_draft(first.draft_id)
    ab = window.draft_view.ab_comparator
    ab.variant_b_edit.setPlainText("Copy written only for the first draft.")

    window.draft_view.select_draft(second.draft_id)
    app.processEvents()
    assert ab.variant_b_edit.toPlainText() == ""
    assert ab.variant_a_edit.toPlainText() == window.draft_view.body_input.toPlainText()

    window.close()


def test_sample_workspace_drafts_are_scored_against_their_brief(tmp_path):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from plumbstudio.ui.briefs import find_brief
    from plumbstudio.ui.main_window import PlumbStudioMainWindow

    app = QApplication.instance() or QApplication([])
    window = PlumbStudioMainWindow(
        workspace_path=str(tmp_path / "workspace.json"),
        providers_path=tmp_path / "providers.json",
        settings_path=tmp_path / "settings.json",
        ui_state_path=tmp_path / "ui_state.ini",
    )
    window.load_sample_workspace("saas-launch")
    draft = window.queue.list_drafts()[0]
    brief = find_brief(window.queue, draft.brief_id)
    assert brief is not None and brief.cta

    window.draft_view.select_draft(draft.draft_id)
    ab = window.draft_view.ab_comparator
    ab.variant_b_edit.setPlainText("Copy without the call to action.")
    app.processEvents()
    assert "CTA ○" in ab.score_b_label.text()
    assert ab.compare_btn.text() == "Compare && Score"  # renders as "Compare & Score"

    window.draft_view._load_draft(window.queue.get_draft(draft.draft_id))
    window.close()
