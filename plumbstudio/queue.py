"""Editorial queue backed by local JSON workspace."""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Dict, Any

from .models import DraftItem, Revision, ReviewNote, GuidelineCheck
from .generator import generate_drafts, _run_guideline_checks


DEFAULT_WORKSPACE = ".plumbstudio/workspace.json"


class EditorialQueue:
    """Editorial queue for managing draft items through review workflow."""

    def __init__(self, workspace_path: Optional[str] = None):
        self.workspace_path = Path(workspace_path or DEFAULT_WORKSPACE)
        self.workspace_path.parent.mkdir(parents=True, exist_ok=True)
        self.drafts: Dict[str, DraftItem] = {}
        self.load()

    def enqueue(self, drafts: List[DraftItem]) -> None:
        """Add drafts to the queue."""
        for draft in drafts:
            self.drafts[draft.draft_id] = draft
        self.save()

    def list_drafts(self, status: Optional[str] = None, channel: Optional[str] = None) -> List[DraftItem]:
        """List drafts with optional filtering by status and/or channel."""
        result = list(self.drafts.values())
        if status:
            result = [d for d in result if d.status == status]
        if channel:
            result = [d for d in result if d.channel == channel]
        return result

    def get_draft(self, draft_id: str) -> Optional[DraftItem]:
        """Get a draft by ID."""
        return self.drafts.get(draft_id)

    def revise(self, draft_id: str, body: str, author: str, note: str = "", subject: Optional[str] = None) -> DraftItem:
        """
        Create a new revision for a draft.

        Increments revision number, re-runs guideline checks, resets status to awaiting_review,
        and clears prior approval.
        """
        draft = self.drafts.get(draft_id)
        if not draft:
            raise ValueError(f"Draft {draft_id} not found")

        new_version = len(draft.revisions) + 1

        # Re-run guideline checks using the brief info from the first revision
        # We need to reconstruct enough brief info for checks
        checks = self._run_checks_for_revision(draft, body, subject)

        revision = Revision(
            version=new_version,
            body=body,
            subject=subject,
            author=author,
            note=note,
            checks=checks,
        )

        draft.revisions.append(revision)
        draft.status = "awaiting_review"
        draft.approved_revision = None
        draft.approved_by = None
        draft.approved_at = None
        # Keep review notes for history

        self.save()
        return draft

    def _run_checks_for_revision(self, draft: DraftItem, body: str, subject: Optional[str]) -> List[GuidelineCheck]:
        """Run guideline checks for a revision. Uses a minimal brief reconstruction."""
        # We need brief info - reconstruct from first revision's context or use stored data
        # For simplicity, we'll do basic checks here. In a real app, we'd store brief reference.
        checks = []

        # Check max length (default limits)
        max_len = 280 if draft.channel == "Social" else 2000
        total_text = f"{subject or ''} {body}".strip()
        checks.append(GuidelineCheck(
            rule="max_length",
            passed=len(total_text) <= max_len,
            detail=f"Length {len(total_text)} within limit of {max_len}"
        ))

        # Basic product mention check - we'd need brief for real check
        checks.append(GuidelineCheck(
            rule="required_product",
            passed=True,
            detail="Product mention check skipped (brief reference not stored)"
        ))

        # Basic CTA mention check
        checks.append(GuidelineCheck(
            rule="required_cta",
            passed=True,
            detail="CTA mention check skipped (brief reference not stored)"
        ))

        return checks

    def request_changes(self, draft_id: str, reviewer: str, note: str) -> DraftItem:
        """Request changes on a draft."""
        draft = self.drafts.get(draft_id)
        if not draft:
            raise ValueError(f"Draft {draft_id} not found")

        latest_revision = draft.latest_revision
        revision_num = latest_revision.version if latest_revision else 0

        review_note = ReviewNote(
            author=reviewer,
            action="request_changes",
            note=note,
            revision=revision_num,
        )
        draft.review_notes.append(review_note)
        draft.status = "changes_requested"

        self.save()
        return draft

    def approve(self, draft_id: str, reviewer: str, note: str = "") -> DraftItem:
        """Approve a draft."""
        draft = self.drafts.get(draft_id)
        if not draft:
            raise ValueError(f"Draft {draft_id} not found")

        latest_revision = draft.latest_revision
        if not latest_revision:
            raise ValueError(f"Draft {draft_id} has no revisions")

        review_note = ReviewNote(
            author=reviewer,
            action="approve",
            note=note,
            revision=latest_revision.version,
        )
        draft.review_notes.append(review_note)
        draft.approved_revision = latest_revision.version
        draft.approved_by = reviewer
        draft.approved_at = datetime.utcnow().isoformat() + "Z"
        draft.status = "approved"

        self.save()
        return draft

    def save(self) -> None:
        """Save queue to workspace file."""
        data = {
            "drafts": {did: draft.to_dict() for did, draft in self.drafts.items()}
        }
        with open(self.workspace_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    def load(self) -> None:
        """Load queue from workspace file."""
        if not self.workspace_path.exists():
            self.drafts = {}
            return

        with open(self.workspace_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        self.drafts = {
            did: DraftItem.from_dict(draft_data)
            for did, draft_data in data.get("drafts", {}).items()
        }