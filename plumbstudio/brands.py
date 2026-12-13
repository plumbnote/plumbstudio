"""Which brand a draft belongs to, and the demo brand that keeps sample data apart from real work."""

from __future__ import annotations

from typing import Iterable, List, Optional, Set

from .brief_store import LEGACY_BRAND_ID, BriefStore
from .models import BrandProfile, DraftItem
from .queue import EditorialQueue
from .scheduler import LocalSchedulingAdapter
from .templates import SAMPLE_REVIEWER, get_starter_template

DEMO_BRAND_ID = "demo"

# Who approved sample drafts: 1.2.0 onwards, and "sample-lead" in 1.1.0.
_SAMPLE_REVIEWERS = {SAMPLE_REVIEWER, "sample-lead"}
_DEMO_BRIEF = (get_starter_template("field-notes-demo") or {}).get("brief", {})
# Text only the demo campaign's generated copy contains (Field Notes Kit is a made-up product).
_DEMO_MARKERS = tuple(m for m in (_DEMO_BRIEF.get("product"), _DEMO_BRIEF.get("benefit")) if m)


def demo_brand() -> BrandProfile:
    """The brand the sample campaign is loaded into, never mixed with a real brand."""
    return BrandProfile(
        brand_id=DEMO_BRAND_ID,
        name="Field Notes",
        website="https://example.com",
        products=["Field Notes Kit"],
        voice="Practical and direct",
        default_channels=["Email", "Social", "LinkedIn"],
        demo=True,
    )


def belongs_to(draft: DraftItem, brand: Optional[BrandProfile], legacy_owner: str = "") -> bool:
    """Whether ``draft`` is shown while ``brand`` is selected.

    Drafts made before brands existed (no ``brand_id``) belong to ``legacy_owner`` (the
    "My brand" carried over from brand.json) when there is one, else to every real brand,
    so they are never hidden. The demo brand shows only its own drafts.
    """
    if brand is None:
        return True
    if draft.brand_id == brand.brand_id:
        return True
    if draft.brand_id or brand.demo:
        return False
    return not legacy_owner or brand.brand_id == legacy_owner


def drafts_for(
    drafts: Iterable[DraftItem], brand: Optional[BrandProfile], legacy_owner: str = ""
) -> List[DraftItem]:
    return [draft for draft in drafts if belongs_to(draft, brand, legacy_owner)]


def legacy_owner(brands: Iterable[BrandProfile]) -> str:
    """The brand that pre-brand drafts belong to: "My brand" if the workspace has it, else ""."""
    return LEGACY_BRAND_ID if any(b.brand_id == LEGACY_BRAND_ID for b in brands) else ""


def _is_old_sample(draft: DraftItem) -> bool:
    """A sample draft loaded by a release before brands: a sample approval, or the demo's copy."""
    if draft.approved_by in _SAMPLE_REVIEWERS or any(n.author in _SAMPLE_REVIEWERS for n in draft.review_notes):
        return True
    first = draft.revisions[0] if draft.revisions else None
    if first is None or first.author != "generator":
        return False
    text = f"{first.subject or ''}\n{first.body}"
    return any(marker in text for marker in _DEMO_MARKERS)


def demo_draft_ids(queue: EditorialQueue) -> Set[str]:
    """Drafts of the demo brand, plus sample drafts loaded by releases before brands.

    Old sample loads are found by their sample approval (no real reviewer has those names)
    or by the demo campaign's generated copy (the made-up "Field Notes Kit"), plus every
    draft generated from the same brief.
    """
    drafts = queue.list_drafts()
    ids = {d.draft_id for d in drafts if d.brand_id == DEMO_BRAND_ID}
    sample_briefs = {d.brief_id for d in drafts if not d.brand_id and _is_old_sample(d)}
    ids |= {d.draft_id for d in drafts if not d.brand_id and d.brief_id in sample_briefs}
    return ids


def has_demo_data(queue: EditorialQueue, store: BriefStore) -> bool:
    brands, _active = store.load_brands()
    return bool(demo_draft_ids(queue)) or any(b.demo for b in brands)


def clear_demo_data(queue: EditorialQueue, scheduler: LocalSchedulingAdapter, store: BriefStore) -> int:
    """Delete the demo drafts, their schedules and briefs, and the demo brand. Returns drafts removed."""
    ids = demo_draft_ids(queue)
    brief_ids = {queue.drafts[did].brief_id for did in ids}
    scheduler.remove_for_drafts(ids)
    removed = queue.remove_drafts(ids)
    store.remove_briefs(brief_ids)
    brands, _active = store.load_brands()
    for brand in brands:
        if brand.demo:
            store.remove_brand(brand.brand_id)
    return removed
