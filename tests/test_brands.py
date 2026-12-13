"""Brand profiles, the demo brand, Save revision, F1 and the Guide button (1.3.0 hands-on test)."""

from __future__ import annotations

import json

import pytest

from plumbstudio.brands import (
    DEMO_BRAND_ID,
    belongs_to,
    clear_demo_data,
    demo_brand,
    demo_draft_ids,
)
from plumbstudio.brief_store import LEGACY_BRAND_ID, BriefStore
from plumbstudio.generator import generate_drafts
from plumbstudio.importer import load_brief
from plumbstudio.models import BrandGuidelines, BrandProfile, Brief, DraftItem
from plumbstudio.queue import open_workspace
from plumbstudio.templates import populate_sample_workspace

from test_mvp_hardening import window  # noqa: F401  (window is a fixture)

BRIGHTWELL = BrandProfile(
    brand_id="brightwell",
    name="Brightwell Supply Co.",
    website="https://brightwell.example",
    products=["QuickFit push-fit valves"],
    voice="Practical, British spelling",
    editorial_guidelines="No exclamation marks.",
    banned_terms=["best-in-class"],
    default_channels=["Email", "LinkedIn"],
)


def _brief(brand_id: str = "") -> Brief:
    return Brief(product="QuickFit", benefit="Fits in seconds.", cta="Order today.", audience="UK plumbers",
                 brand_id=brand_id)


# -- storage and back-compat ---------------------------------------------------------------

def test_a_workspace_without_brands_has_none_and_offers_to_create_one(tmp_path):
    assert BriefStore(tmp_path).load_brands() == ([], "")


def test_an_existing_brand_json_carries_over_as_my_brand(tmp_path):
    store = BriefStore(tmp_path)
    store.save_brand(BrandGuidelines(voice="Warm", banned_terms=["cheap"]))
    brands, active = store.load_brands()
    assert active == LEGACY_BRAND_ID
    assert [(b.name, b.voice, b.banned_terms) for b in brands] == [("My brand", "Warm", ["cheap"])]
    assert not store.brands_path.exists()  # reading never writes


def test_brands_are_saved_selected_and_removed(tmp_path):
    store = BriefStore(tmp_path)
    store.upsert_brand(BRIGHTWELL)
    store.upsert_brand(demo_brand())
    brands, active = store.load_brands()
    assert [b.brand_id for b in brands] == ["brightwell", DEMO_BRAND_ID] and active == DEMO_BRAND_ID
    store.set_active_brand("brightwell")
    assert store.load_brands()[1] == "brightwell"
    store.set_active_brand("no-such-brand")
    assert store.load_brands()[1] == "brightwell"
    store.remove_brand("brightwell")
    assert store.load_brands() == ([demo_brand()], DEMO_BRAND_ID)
    saved = json.loads(store.brands_path.read_text(encoding="utf-8"))
    assert saved["brands"][0]["demo"] is True


def test_drafts_and_briefs_belong_to_the_brief_brand_and_old_files_still_load(tmp_path):
    drafts = generate_drafts(_brief("brightwell"), ["Email"])
    assert drafts[0].brand_id == "brightwell"
    # No brand: the saved JSON has no brand_id, so releases before brands can still read it.
    assert "brand_id" not in generate_drafts(_brief(), ["Email"])[0].to_dict()
    assert "brand_id" not in _brief().to_dict()
    old = {"draft_id": "d1", "brief_id": "b1", "channel": "Email", "status": "awaiting_review",
           "revisions": [], "approved_revision": None, "approved_by": None, "approved_at": None,
           "review_notes": []}
    assert DraftItem.from_dict(dict(old)).brand_id == ""
    workspace = tmp_path / "workspace.json"
    workspace.write_text(json.dumps({"drafts": {"d1": old}}), encoding="utf-8")
    queue, _scheduler = open_workspace(str(workspace))
    assert queue.get_draft("d1").brand_id == ""
    assert load_brief({**_brief("brightwell").to_dict()}).brand_id == "brightwell"


def test_drafts_from_before_brands_show_under_every_real_brand_but_not_the_demo():
    legacy, own, other = DraftItem(), DraftItem(brand_id="brightwell"), DraftItem(brand_id="acme")
    assert belongs_to(legacy, BRIGHTWELL) and belongs_to(own, BRIGHTWELL) and not belongs_to(other, BRIGHTWELL)
    assert not belongs_to(legacy, demo_brand())
    assert all(belongs_to(d, None) for d in (legacy, own, other))


# -- demo data ------------------------------------------------------------------------------

def test_clear_demo_data_removes_only_sample_data(tmp_path):
    queue, scheduler = open_workspace(str(tmp_path / "workspace.json"))
    store = BriefStore(tmp_path)
    store.upsert_brand(BRIGHTWELL)
    store.upsert_brand(demo_brand())
    real = generate_drafts(_brief("brightwell"), ["Email"])
    queue.enqueue(real)
    brief, count, schedules = populate_sample_workspace(queue, scheduler, brand_id=DEMO_BRAND_ID)
    store.save_brief(brief)
    # A sample loaded by a release before brands: no brand_id, found by its sample approval.
    _old_brief, old_count, _ = populate_sample_workspace(queue, scheduler)
    assert len(demo_draft_ids(queue)) == count + old_count
    assert len(scheduler.list_schedules()) == 2

    assert clear_demo_data(queue, scheduler, store) == count + old_count
    assert [d.draft_id for d in queue.list_drafts()] == [real[0].draft_id]
    assert scheduler.list_schedules() == []
    assert store.load_brief(brief.brief_id) is None
    assert store.load_brands() == ([BRIGHTWELL], "brightwell")
    reopened, _ = open_workspace(str(tmp_path / "workspace.json"))
    assert list(reopened.drafts) == [real[0].draft_id]


# -- the desktop app ------------------------------------------------------------------------

def test_first_run_offers_create_your_brand(window):
    assert window.active_brand is None
    assert not window.brief_view.brand_card.isHidden()
    assert not window.edit_brand_btn.isEnabled()
    window.save_brand(BRIGHTWELL)
    assert window.active_brand == BRIGHTWELL
    assert window.brief_view.brand_card.isHidden()
    assert window.brief_view.voice_input.text() == "Practical, British spelling"
    assert window.brief_view.selected_channels() == ["Email", "LinkedIn"]
    assert window.brief_view.build_brief().brand_id == "brightwell"
    assert "Brightwell Supply Co." in window.status_label.text()


def test_brand_profile_dialog_needs_a_name_and_keeps_the_id(window):
    from PySide6.QtWidgets import QDialogButtonBox

    from plumbstudio.ui.brand_dialog import BrandProfileDialog

    dialog = BrandProfileDialog(parent=window)
    assert not dialog.buttons.button(QDialogButtonBox.Save).isEnabled()
    dialog.name_input.setText("Acme")
    dialog.products_input.setPlainText("Valve, 15 mm\nElbow")
    dialog.banned_input.setPlainText("best-in-class, world-class")
    assert dialog.buttons.button(QDialogButtonBox.Save).isEnabled()
    profile = dialog.profile()
    assert profile.products == ["Valve, 15 mm", "Elbow"]
    assert profile.banned_terms == ["best-in-class", "world-class"]
    edited = BrandProfileDialog(BRIGHTWELL, parent=window)
    edited.name_input.setText("Brightwell Ltd")
    assert edited.profile().brand_id == "brightwell" and edited.profile().name == "Brightwell Ltd"


def test_sample_goes_into_a_labelled_demo_brand_and_can_be_cleared(window):
    window.save_brand(BRIGHTWELL)
    window.queue.enqueue(generate_drafts(_brief("brightwell"), ["Email"]))
    window.draft_view.refresh_queue_list()

    assert window.load_sample_workspace() == 3
    assert window.active_brand.demo and window.brand_combo.currentText() == "Field Notes · Demo"
    assert not window.demo_banner.isHidden()
    assert window.draft_view.draft_list.count() == 3  # the sample only, not Brightwell's draft
    assert window.schedule_view.table.rowCount() == 1

    window.select_brand("brightwell")
    assert window.demo_banner.isHidden()
    assert window.draft_view.draft_list.count() == 1  # Brightwell's draft only
    assert window.schedule_view.table.rowCount() == 0

    from PySide6.QtWidgets import QMessageBox

    window.answers["Clear demo data?"] = QMessageBox.Yes
    assert window.clear_demo_data() == 3
    assert len(window.queue.list_drafts()) == 1
    assert [window.brand_combo.itemText(i) for i in range(window.brand_combo.count())] == ["Brightwell Supply Co."]


def test_save_revision_is_apart_from_review_and_needs_changed_copy(window):
    from PySide6.QtWidgets import QGroupBox

    window.load_sample_workspace()
    view = window.draft_view
    view.select_draft(window.queue.list_drafts()[1].draft_id)
    assert not view.save_revision_btn.isEnabled()
    view.author_input.setText("Sam")
    view.note_input.setText("Looks good")
    assert not view.save_revision_btn.isEnabled()  # name and note alone never make a revision
    view.body_input.setPlainText(view.body_input.toPlainText() + " Extra line.")
    assert view.save_revision_btn.isEnabled()
    review = window.findChild(QGroupBox, "draftReviewBox")
    assert review.isAncestorOf(view.author_input) and review.isAncestorOf(view.approve_btn)
    assert not review.isAncestorOf(view.save_revision_btn)


@pytest.mark.parametrize("page", [1, 2, 3])
def test_f1_opens_the_guide_on_this_page_without_navigating(window, page):
    from plumbstudio.guide import TOURS

    window.nav_list.setCurrentRow(page)
    guide = window.open_guide()
    assert window.nav_list.currentRow() == page
    assert TOURS[guide.tour_index].page == page
    guide.go(1)  # stepping through the tour does follow it
    assert window.nav_list.currentRow() == TOURS[guide.tour_index].page
    guide.close()


def test_sidebar_guide_button_and_first_run_guide(window):
    window.nav_list.setCurrentRow(2)
    window.guide_button.click()
    assert window._guide.isVisible() and window.nav_list.currentRow() == 2
    window._guide.close()
    assert window.show_first_run_guide() is True
    window._guide.close()
    assert window.show_first_run_guide() is False  # once only


# -- 1.3.1 re-test: old sample drafts leaked into a new brand --------------------------------

def _old_sample_drafts(approver=None):
    """Field Notes Kit drafts as an earlier release left them: no brand, maybe no approval."""
    from plumbstudio.templates import get_starter_template

    brief = Brief.from_dict(get_starter_template("field-notes-demo")["brief"])
    drafts = generate_drafts(brief, ["Email", "Social", "LinkedIn"])
    if approver:
        drafts[0].approved_by = approver
    return drafts


@pytest.mark.parametrize("approver", [None, "sample-lead"])
def test_old_sample_drafts_are_recognised_without_the_new_sample_approval(tmp_path, approver):
    queue, scheduler = open_workspace(str(tmp_path / "workspace.json"))
    old = _old_sample_drafts(approver)
    real = generate_drafts(_brief(), ["Email"])  # a real draft made before brands
    queue.enqueue(old + real)
    assert demo_draft_ids(queue) == {d.draft_id for d in old}
    store = BriefStore(tmp_path)
    assert clear_demo_data(queue, scheduler, store) == 3
    assert [d.draft_id for d in queue.list_drafts()] == [real[0].draft_id]


def test_a_real_draft_that_mentions_nothing_of_the_demo_is_kept(tmp_path):
    queue, scheduler = open_workspace(str(tmp_path / "workspace.json"))
    edited = generate_drafts(_brief(), ["Email"])[0]
    edited.revisions[0].author = "Sam"  # hand-written copy is never treated as sample data
    edited.revisions[0].body = "Field Notes Kit is our competitor."
    queue.enqueue([edited])
    assert demo_draft_ids(queue) == set()


def test_pre_brand_drafts_belong_to_my_brand_when_it_exists():
    my_brand = BrandProfile(brand_id=LEGACY_BRAND_ID, name="My brand")
    legacy = DraftItem()
    assert belongs_to(legacy, my_brand, LEGACY_BRAND_ID)
    assert not belongs_to(legacy, BRIGHTWELL, LEGACY_BRAND_ID)
    assert belongs_to(legacy, BRIGHTWELL)  # no My brand: still shown, never hidden


def test_a_new_brand_does_not_show_old_drafts_from_my_brand(window):
    BriefStore(window.workspace_path.parent).save_brand(BrandGuidelines(voice="Warm"))
    real = generate_drafts(_brief(), ["Email"])
    window.queue.enqueue(_old_sample_drafts() + real)
    window.reload_brands()
    assert window.active_brand.brand_id == LEGACY_BRAND_ID
    assert window.draft_view.draft_list.count() == 4  # My brand: everything made before brands

    window.save_brand(BrandProfile(brand_id="kettlewick", name="Kettlewick Tea Co."))
    assert window.draft_view.draft_list.count() == 0  # nothing leaks into the new brand

    from PySide6.QtWidgets import QMessageBox

    window.select_brand(LEGACY_BRAND_ID)
    window.answers["Clear demo data?"] = QMessageBox.Yes
    assert window.clear_demo_data() == 3
    assert window.draft_view.draft_list.count() == 1
    assert [d.draft_id for d in window.queue.list_drafts()] == [real[0].draft_id]
