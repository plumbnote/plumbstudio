"""Data models for PlumbStudio."""

from dataclasses import dataclass, field, asdict
from ._io import utc_now_iso
from typing import Optional, List, Dict, Any
import uuid


# "delivered" is the stored key (kept for existing workspaces). Nothing is ever
# sent by PlumbStudio, so it is always shown as a manual tick-off.
_STATUS_LABELS = {"delivered": "Marked posted"}


def status_label(status: str) -> str:
    """Human label for a draft or schedule status key."""
    return _STATUS_LABELS.get(status) or status.replace("_", " ").capitalize()


def preview_text(text: str, width: int) -> str:
    """``text`` on one line, at most ``width`` characters, cut after a whole word with "…"."""
    line = " ".join(text.split())
    if len(line) <= width:
        return line
    cut = line[: width - 1].rsplit(" ", 1)[0]  # no space at all: keep the hard cut
    return cut.rstrip(" ,.;:-") + "…"


@dataclass
class BrandGuidelines:
    """Brand guidelines including voice, editorial rules, and channel constraints."""

    voice: str = ""
    editorial_guidelines: str = ""
    banned_terms: List[str] = field(default_factory=list)
    channel_max_lengths: Dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "BrandGuidelines":
        return cls(**data)


@dataclass
class Brief:
    """Product brief containing all information needed to generate channel drafts."""

    brief_id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    product: str = ""
    benefit: str = ""
    cta: str = ""
    audience: str = ""
    product_facts: List[str] = field(default_factory=list)
    audience_notes: str = ""
    editorial_guidelines: str = ""
    brand: Optional[BrandGuidelines] = None

    def to_dict(self) -> Dict[str, Any]:
        result = asdict(self)
        if self.brand:
            result["brand"] = self.brand.to_dict()
        return result

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Brief":
        brand_data = data.pop("brand", None)
        brand = BrandGuidelines.from_dict(brand_data) if brand_data else None
        return cls(brand=brand, **data)


@dataclass
class GuidelineCheck:
    """Result of an automated editorial guideline check."""

    rule: str
    passed: bool
    detail: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "GuidelineCheck":
        return cls(**data)


@dataclass
class Revision:
    """A single revision of a draft."""

    version: int
    body: str
    subject: Optional[str] = None
    author: str = ""
    note: str = ""
    created_at: str = field(default_factory=utc_now_iso)
    checks: List[GuidelineCheck] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        result = asdict(self)
        result["checks"] = [c.to_dict() for c in self.checks]
        return result

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Revision":
        checks_data = data.pop("checks", [])
        checks = [GuidelineCheck.from_dict(c) for c in checks_data]
        return cls(checks=checks, **data)


@dataclass
class ReviewNote:
    """A review note from a reviewer."""

    author: str
    action: str
    note: str
    revision: int
    created_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ReviewNote":
        return cls(**data)


@dataclass
class DraftItem:
    """A draft item in the editorial queue."""

    draft_id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    brief_id: str = ""
    channel: str = ""
    status: str = "awaiting_review"
    revisions: List[Revision] = field(default_factory=list)
    approved_revision: Optional[int] = None
    approved_by: Optional[str] = None
    approved_at: Optional[str] = None
    review_notes: List[ReviewNote] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        result = asdict(self)
        result["revisions"] = [r.to_dict() for r in self.revisions]
        result["review_notes"] = [n.to_dict() for n in self.review_notes]
        return result

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "DraftItem":
        revisions_data = data.pop("revisions", [])
        review_notes_data = data.pop("review_notes", [])
        return cls(
            revisions=[Revision.from_dict(r) for r in revisions_data],
            review_notes=[ReviewNote.from_dict(n) for n in review_notes_data],
            **data,
        )

    @property
    def latest_revision(self) -> Optional[Revision]:
        return self.revisions[-1] if self.revisions else None


@dataclass
class ScheduleRecord:
    """A scheduling record for a draft."""

    schedule_id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    draft_id: str = ""
    channel: str = ""
    revision: int = 0
    scheduled_for: str = ""
    adapter: str = "local"
    status: str = "scheduled"
    delivered_at: Optional[str] = None
    receipt: Optional[str] = None
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ScheduleRecord":
        return cls(**data)