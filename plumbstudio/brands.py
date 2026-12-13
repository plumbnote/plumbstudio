"""Which brand a draft belongs to, and the demo brand that keeps sample data apart from real work."""

from __future__ import annotations

from typing import Iterable, List, Optional, Set

from .brief_store import BriefStore
from .models import BrandProfile, DraftItem
from .queue import EditorialQueue
from .scheduler import LocalSchedulingAdapter
from .templates import SAMPLE_REVIEWER

DEMO_BRAND_ID = "demo"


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


def belongs_to(draft: DraftItem, brand: Optional[BrandProfile]) -> bool:
    """Whether ``draft`` is shown while ``brand`` is selected.

    Drafts made before brands existed (no ``brand_id``) show under every real brand, so an
    existing workspace looks the same; the demo brand shows only its own drafts.
    """
    if brand is None:
        return True
    if draft.brand_id == brand.brand_id:
        return True
    return not draft.brand_id and not brand.demo


def drafts_for(drafts: Iterable[DraftItem], brand: Optional[BrandProfile]) -> List[DraftItem]:
    return [draft for draft in drafts if belongs_to(draft, brand)]


def demo_draft_ids(queue: EditorialQueue) -> Set[str]:
    """Drafts of the demo brand, plus sample drafts loaded by releases before brands.

    Old sample loads are found by their sample approval (SAMPLE_REVIEWER, which no real
    reviewer is called) and the drafts generated from the same brief.
    """
    drafts = queue.list_drafts()
    ids = {d.draft_id for d in drafts if d.brand_id == DEMO_BRAND_ID}
    sample_briefs = {
        d.brief_id
        for d in drafts
        if not d.brand_id and any(note.author == SAMPLE_REVIEWER for note in d.review_notes)
    }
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
