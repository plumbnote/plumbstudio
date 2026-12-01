"""Global full-text search and tag filtering across drafts, starter templates, and presets."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional

from .models import DraftItem
from .presets import BrandPreset


@dataclass
class SearchHit:
    """A single global search result."""

    kind: str  # "draft" | "template" | "preset"
    item_id: str
    title: str
    snippet: str
    tags: List[str] = field(default_factory=list)


def search_workspace(
    query: str,
    drafts: Optional[Iterable[DraftItem]] = None,
    templates: Optional[Iterable[Dict[str, Any]]] = None,
    presets: Optional[Iterable[BrandPreset]] = None,
    tag: Optional[str] = None,
) -> List[SearchHit]:
    """Run case-insensitive full-text and optional tag filtering across workspace entities."""
    needle = (query or "").strip().lower()
    tag_filter = (tag or "").strip().lower()
    hits: List[SearchHit] = []

    for draft in drafts or []:
        rev = draft.latest_revision
        subject = rev.subject if rev and rev.subject else ""
        body = rev.body if rev else ""
        tags = [draft.channel.lower(), draft.status.lower(), "draft"]
        if tag_filter and tag_filter not in tags:
            continue
        haystack = f"{draft.draft_id} {draft.channel} {draft.status} {subject} {body}".lower()
        if not needle or needle in haystack:
            preview = " ".join((subject or body).split())[:80]
            hits.append(
                SearchHit(
                    kind="draft",
                    item_id=draft.draft_id,
                    title=f"[Draft] {draft.channel} ({draft.draft_id}) · {draft.status}",
                    snippet=preview,
                    tags=tags,
                )
            )

    for tpl in templates or []:
        tid = str(tpl.get("id") or "")
        title = str(tpl.get("title") or tid)
        desc = str(tpl.get("description") or "")
        brief = tpl.get("brief") or {}
        tags = ["template"]
        if tag_filter and tag_filter not in tags:
            continue
        haystack = (
            f"{tid} {title} {desc} {brief.get('product', '')} "
            f"{brief.get('audience', '')} {brief.get('benefit', '')}"
        ).lower()
        if not needle or needle in haystack:
            hits.append(
                SearchHit(
                    kind="template",
                    item_id=tid,
                    title=f"[Template] {title}",
                    snippet=desc[:80],
                    tags=tags,
                )
            )

    for preset in presets or []:
        tags = ["preset"] + [ch.lower() for ch in preset.channels]
        if tag_filter and tag_filter not in tags:
            continue
        haystack = (
            f"{preset.preset_id} {preset.name} {preset.description} "
            f"{preset.brand.voice} {' '.join(preset.channels)}"
        ).lower()
        if not needle or needle in haystack:
            hits.append(
                SearchHit(
                    kind="preset",
                    item_id=preset.preset_id,
                    title=f"[Preset] {preset.name}",
                    snippet=preset.brand.voice or preset.description[:80],
                    tags=tags,
                )
            )

    return hits
